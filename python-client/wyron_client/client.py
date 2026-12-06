from urllib.parse import quote
import httpx
import grpc
from dataclasses import dataclass, field, fields
from typing import List, Optional, Dict, Any, Protocol
import pyqrcode
from .wyron_proto import auth_pb2
from .wyron_proto import auth_pb2_grpc
from .wyron_proto import server_pb2
from .wyron_proto import server_pb2_grpc
from .wyron_proto import user_pb2
from .wyron_proto import user_pb2_grpc
from google.protobuf.empty_pb2 import Empty


# =========================================================
# Exceptions
# =========================================================

class InterfaceNotFound(Exception):
    pass


class InterfaceMissingKey(Exception):
    pass


# =========================================================
# Models
# =========================================================

@dataclass
class WireGuardInterface:
    name: str
    display_name: Optional[str] = None
    subnet: Optional[str] = None
    endpoint: Optional[str] = None
    dns: Optional[str] = None
    port: Optional[int] = None
    created_at: Optional[int] = None
    public_key: Optional[str] = None
    mtu: int = 0
    persistent_keepalive: Optional[int] = None
    mirror_source_server: Optional[str] = None
    mirror_status: Optional[str] = None
    mirror_removing: bool = False


@dataclass
class Server:
    name: str
    address: str
    username: str
    display_name: Optional[str] = None
    created_at: Optional[int] = None
    interfaces: List[WireGuardInterface] = field(default_factory=list)
    kind: Optional[str] = None
    node_status: Optional[str] = None

class ServerResolver(Protocol):
    def get_server(self, server_id: str) -> Server: ...

@dataclass
class PeerState:
    server_id: str
    interface: str
    allowed_address: str
    private_key: Optional[str] = None

    endpoint_address: Optional[str] = None
    interface_public_key: Optional[str] = None
    dns: Optional[str] = None
    mtu: Optional[int] = None
    persistent_keepalive: Optional[int] = None
    server_display_name: Optional[str] = None
    interface_display_name: Optional[str] = None
    _client: Optional[ServerResolver] = field(default=None, repr=False)

    def bind_client(self, client: ServerResolver):
        self._client = client

    def _resolve_server(self) -> Server:

        if not self._client:
            raise InterfaceNotFound("Peer has no client bound")

        return self._client.get_server(self.server_id)


    def _resolve_iface(self) -> WireGuardInterface:
        server = self._resolve_server()

        iface = next(
            (i for i in server.interfaces if i.name == self.interface),
            None
        )

        if not iface:
            raise InterfaceNotFound(
                f"Interface '{self.interface}' not found on server '{self.server_id}'"
            )

        return iface

    def generate_config(self) -> str:
        if not self.private_key:
            raise InterfaceMissingKey("Peer private_key missing")

        endpoint = self.endpoint_address
        public_key = self.interface_public_key
        dns = self.dns
        if not endpoint or not public_key:
            iface = self._resolve_iface()
            if not iface.endpoint or not iface.port or not iface.public_key:
                raise InterfaceMissingKey("Interface endpoint or public_key missing")
            host = f"[{iface.endpoint}]" if ":" in iface.endpoint else iface.endpoint
            endpoint = f"{host}:{iface.port}"
            public_key = iface.public_key
            dns = iface.dns

        lines = [
            "[Interface]",
            f"Address = {self.allowed_address}",
            f"PrivateKey = {self.private_key}",
        ]
        if dns:
            lines.append(f"DNS = {dns}")
        if self.mtu:
            lines.append(f"MTU = {self.mtu}")

        lines.extend(["", "[Peer]", "AllowedIPs = 0.0.0.0/0",
                      f"Endpoint = {endpoint}", f"PublicKey = {public_key}"])
        if self.persistent_keepalive is not None:
            lines.append(f"PersistentKeepalive = {self.persistent_keepalive}")

        return "\n".join(lines) + "\n"

    def save_qr(self, file_path: str, scale: int = 6) -> None:
        # QR contains the config text exactly

        config = self.generate_config()
        qr = pyqrcode.create(config)
        qr.png(file_path, scale=scale)


@dataclass
class User:
    user_key: str
    sub_token: str
    social_id: int
    active: bool
    traffic_limit: int
    usage: int
    duration_seconds: int
    created_at: int
    first_connected_at: int
    last_connected_at: int
    created_by: str

    peers: List[PeerState] = field(default_factory=list)
    total_usage: int = 0
    on_hold_seconds: int = 0
    hold_started_at: int = 0
    fixed_expires_at: int = 0


# =========================================================
# Client
# =========================================================

class WyronClient:
    def __init__(self, base_url: str, username: str, password: str, timeout: int = 15):
        self.base_url = base_url.rstrip("/") + "/api"
        self.username = username
        self.password = password
        self.token: Optional[str] = None
        self.timeout = timeout
        self.session = httpx.Client(
            http2=True,
            timeout=httpx.Timeout(timeout),
            limits=httpx.Limits(
                max_connections=50,
                max_keepalive_connections=20,
            ),
        )

        self.login()

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        return headers

    def _request(self, method: str, path: str, **kwargs) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"

        response = self.session.request(
            method,
            url,
            headers=self._headers(),
            timeout=self.timeout,
            **kwargs,
        )

        # Auto re-login on 401
        if response.status_code == 401 and self.token and path != "/auth/logout":
            self.login()
            response = self.session.request(
                method,
                url,
                headers=self._headers(),
                timeout=self.timeout,
                **kwargs,
            )

        response.raise_for_status()

        return response.json()

    # ---------------------------
    # Auth
    # ---------------------------

    def login(self) -> None:
        r = self.session.post(
            f"{self.base_url}/auth/login",
            json={"username": self.username, "password": self.password},
            timeout=self.timeout,
        )

        r.raise_for_status()

        token = r.json().get("token")
        if not token:
            raise Exception("Login failed: token missing in response")
        self.token = token

    # ---------------------------
    # Parsing helpers
    # ---------------------------

    @staticmethod
    def _parse_server(s: Dict[str, Any]) -> Server:
        interface_fields = {item.name for item in fields(WireGuardInterface)}
        interfaces = [
            WireGuardInterface(**{key: value for key, value in iface.items() if key in interface_fields})
            for iface in (s.get("interfaces") or [])
        ]
        s2 = dict(s)
        s2["interfaces"] = interfaces
        server_fields = {item.name for item in fields(Server)}
        return Server(**{key: value for key, value in s2.items() if key in server_fields})

    @staticmethod
    def _parse_user(u: Dict[str, Any]) -> User:
        peers = [PeerState(**peer) for peer in (u.get("peers") or [])]
        u2 = dict(u)
        u2["peers"] = peers
        user_fields = {item.name for item in fields(User)}
        return User(**{key: value for key, value in u2.items() if key in user_fields})

    # =========================================================
    # Servers
    # =========================================================

    def list_servers(self) -> List[Server]:
        data = self._request("GET", "/servers")
        return [self._parse_server(s) for s in (data.get("data") or [])]

    def get_server(self, server_id: str) -> Server:
        data = self._request("GET", f"/servers/{quote(server_id, safe='')}")
        return self._parse_server(data["data"])

    def create_or_update_server_raw(self, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", "/servers", json=payload)

    def create_or_update_server(self, payload: Dict[str, Any]) -> Server:
        res = self.create_or_update_server_raw(payload)
        name = res.get("name")
        if not name:
            raise Exception("server create/update succeeded but 'name' missing")
        return self.get_server(name)

    def delete_server(self, server_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/servers/{quote(server_id, safe='')}")

    def update_interface(self, server_id: str, payload: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("POST", f"/servers/{quote(server_id, safe='')}/interfaces", json=payload)

    def delete_interface(self, server_id: str, interface_name: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/servers/{quote(server_id, safe='')}/interfaces/{quote(interface_name, safe='')}")

    # =========================================================
    # Users
    # =========================================================

    def list_users(
        self,
        social_id: Optional[int] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        skip: int = 0,
        sort: str = "created_at",
        order: str = "desc",
        owner: Optional[str] = None,
    ) -> List[User]:
        params: Dict[str, Any] = {
            "limit": limit,
            "skip": skip,
            "sort": sort,
            "order": order,
        }
        if social_id is not None:
            params["social_id"] = social_id
        if status:
            params["status"] = status
        if search:
            params["search"] = search

        if owner is not None:
            params["owner"] = owner

        data = self._request("GET", "/users", params=params)

        users: List[User] = []
        for u in (data.get("result") or []):
            user = self._parse_user(u)
            for peer in user.peers:
                peer.bind_client(self)
            users.append(user)
        return users


    def get_user(self, user_id: str) -> User:
        data = self._request("GET", f"/users/{quote(user_id, safe='')}")
        user = self._parse_user(data["result"])
        if user.peers:
            for peer in user.peers:
                peer.bind_client(self)

        return user

    def create_user(self, payload: Dict[str, Any]) -> User:
        data = self._request("POST", "/users", json=payload)
        user = self._parse_user(data["result"])
        if user.peers:
            for peer in user.peers:
                peer.bind_client(self)

        return user

    def edit_user(self, user_id: str, payload: Dict[str, Any]) -> User:
        data = self._request("PATCH", f"/users/{quote(user_id, safe='')}", json=payload)
        user = self._parse_user(data["result"])
        for peer in user.peers:
            peer.bind_client(self)
        return user

    def delete_user(self, user_id: str) -> Dict[str, Any]:
        return self._request("DELETE", f"/users/{quote(user_id, safe='')}")

    def enable_user(self, user_id: str) -> Dict[str, Any]:
        return self._request("POST", f"/users/{quote(user_id, safe='')}/enable")

    def disable_user(self, user_id: str) -> Dict[str, Any]:
        return self._request("POST", f"/users/{quote(user_id, safe='')}/disable")

    def reset_usage(self, user_id: str) -> Dict[str, Any]:
        return self._request("POST", f"/users/{quote(user_id, safe='')}/reset-usage")

    def metrics(self) -> Dict[str, Any]:
        return self._request("GET", "/users/metrics")

    def me(self) -> Dict[str, Any]:
        return self._request("GET", "/auth/me")

    def logout(self) -> Dict[str, Any]:
        result = self._request("POST", "/auth/logout")
        self.token = None
        self.session.cookies.clear()
        return result

    def create_reseller(self, username: str, password: str) -> None:
        self._request("POST", "/auth/create-admin", json={"username": username, "password": password})

    def delete_reseller(self, username: str, confirmation: str, delete_users: bool = False) -> Dict[str, Any]:
        return self._request("DELETE", f"/auth/accounts/{quote(username, safe='')}",
                             json={"confirmation": confirmation, "delete_users": delete_users})

    def list_accounts(self) -> Dict[str, Any]:
        return self._request("GET", "/auth/accounts")

    def update_account(self, username: str, changes: Dict[str, Any]) -> Dict[str, Any]:
        return self._request("PATCH", f"/auth/accounts/{quote(username, safe='')}", json=changes)

    def change_password(self, current: str, new: str) -> None:
        self._request("POST", "/auth/password", json={"current_password": current, "new_password": new})
        self.token = None
        self.session.cookies.clear()

    def list_user_owners(self) -> List[str]:
        return self._request("GET", "/users/owners")["owners"]

    def usage_history(self, **filters: Any) -> Dict[str, Any]:
        return self._request("GET", "/tools/usage", params=filters)

    def panel_logs(self, **filters: Any) -> List[Dict[str, Any]]:
        return self._request("GET", "/tools/logs", params=filters)

    def reset_reseller_quota(self, username: str) -> Dict[str, Any]:
        return self._request("POST", f"/auth/accounts/{quote(username, safe='')}/reset-quota")

    def list_user_access_options(self) -> List[Dict[str, Any]]:
        return self._request("GET", "/user-access-options")["data"]

    def revoke_sub_token(self, user_id: str) -> User:
        result = self._request("POST", f"/users/{quote(user_id, safe='')}/revoke-sub")
        user = self._parse_user(result["result"])
        for peer in user.peers:
            peer.bind_client(self)
        return user


class WyronGrpcClient:
    def __init__(
        self,
        host: str,
        username: str,
        password: str,
        timeout: int = 15,
        secure: bool = False,
    ):
        self.host = host
        self.username = username
        self.password = password
        self.timeout = timeout
        self.token: Optional[str] = None

        options = [
            ("grpc.keepalive_time_ms", 60000),
            ("grpc.keepalive_timeout_ms", 10000),
            ("grpc.keepalive_permit_without_calls", 1),
            ("grpc.http2.max_pings_without_data", 0),
        ]

        if secure:
            creds = grpc.ssl_channel_credentials()
            self.channel = grpc.secure_channel(host, creds, options=options)
        else:
            self.channel = grpc.insecure_channel(host, options=options)

        self.auth = auth_pb2_grpc.AuthServiceStub(self.channel)
        self.server = server_pb2_grpc.ServerServiceStub(self.channel)
        self.user = user_pb2_grpc.UserServiceStub(self.channel)

        self.login()

    # ---------------------------
    # Internal helpers
    # ---------------------------

    def _metadata(self):
        if not self.token:
            return []
        return [("authorization", f"Bearer {self.token}")]

    def _call(self, func, request):
        try:
            return func(
                request,
                metadata=self._metadata(),
                timeout=self.timeout,
            )
        except grpc.RpcError as e:
            if e.code() == grpc.StatusCode.UNAUTHENTICATED and self.token:
                self.login()
                return func(
                    request,
                    metadata=self._metadata(),
                    timeout=self.timeout,
                )
            raise

    # ---------------------------
    # Auth
    # ---------------------------

    def login(self):
        response = self.auth.Login(
            auth_pb2.LoginRequest(
                username=self.username,
                password=self.password,
            ),
            timeout=self.timeout,
        )
        self.token = response.token

    # =========================================================
    # Servers
    # =========================================================

    def list_servers(self) -> List[Server]:
        response = self._call(self.server.List, Empty())
        return [self._parse_server(s) for s in response.servers]

    def get_server(self, server_id: str) -> Server:
        response = self._call(
            self.server.Get,
            server_pb2.ServerIDRequest(id=server_id),
        )
        return self._parse_server(response)

    def create_or_update_server(self, payload: Dict[str, Any]) -> Server:
        response = self._call(
            self.server.Update,
            server_pb2.UpdateServerRequest(**payload),
        )
        return self._parse_server(response)

    def delete_server(self, server_id: str):
        self._call(
            self.server.Delete,
            server_pb2.ServerIDRequest(id=server_id),
        )

    def update_interface(
        self,
        server_id: str,
        name: str,
        display_name: str,
        endpoint: str,
        dns: str,
    ) -> WireGuardInterface:
        request = server_pb2.InterfaceRequest(
            server_id=server_id,
            name=name,
            display_name=display_name,
            endpoint=endpoint,
            dns=dns,
        )
        response = self._call(self.server.UpdateInterface, request)
        i = response.interface
        return WireGuardInterface(
            name=i.name,
            display_name=i.display_name,
            subnet=i.subnet,
            endpoint=i.endpoint,
            dns=i.dns,
            port=i.port,
            created_at=i.created_at,
            public_key=i.public_key,
        )

    def delete_interface(self, server_id: str, name: str) -> None:
        request = server_pb2.InterfaceRequest(server_id=server_id, name=name)
        self._call(self.server.DeleteInterface, request)

    # =========================================================
    # Users
    # =========================================================

    def list_users(
        self,
        social_id: Optional[int] = None,
        status: Optional[str] = None,
        search: Optional[str] = None,
        limit: int = 50,
        skip: int = 0,
        sort: str = "created_at",
        order: str = "desc",
    ) -> List[User]:

        request = user_pb2.ListUsersRequest(
            limit=limit,
            skip=skip,
            sort=sort,
            order=order,
        )

        if social_id is not None:
            request.social_id = social_id
        if status:
            request.status = status
        if search:
            request.search = search

        response = self._call(self.user.List, request)

        users: List[User] = []

        for u in response.users:
            user = self._parse_user(u)
            for peer in user.peers:
                peer.bind_client(self)
            users.append(user)

        return users

    def get_user(self, user_id: str) -> User:
        response = self._call(
            self.user.Get,
            user_pb2.UserKeyRequest(user_key=user_id),
        )

        user = self._parse_user(response)
        for peer in user.peers:
            peer.bind_client(self)
        return user

    def create_user(self, payload: Dict[str, Any]) -> User:
        request = user_pb2.CreateUserRequest(**payload)

        response = self._call(self.user.Create, request)

        user = self._parse_user(response)
        for peer in user.peers:
            peer.bind_client(self)
        return user

    def edit_user(self, user_id: str, payload: Dict[str, Any]) -> User:
        request = user_pb2.EditUserRequest(user_key=user_id, **payload)
        response = self._call(self.user.Edit, request)

        user = self._parse_user(response)
        for peer in user.peers:
            peer.bind_client(self)
        return user

    def delete_user(self, user_id: str):
        self._call(
            self.user.Delete,
            user_pb2.UserKeyRequest(user_key=user_id),
        )

    def enable_user(self, user_id: str):
        self._call(
            self.user.Enable,
            user_pb2.UserKeyRequest(user_key=user_id),
        )

    def disable_user(self, user_id: str):
        self._call(
            self.user.Disable,
            user_pb2.UserKeyRequest(user_key=user_id),
        )

    def reset_usage(self, user_id: str):
        self._call(
            self.user.ResetUsage,
            user_pb2.UserKeyRequest(user_key=user_id),
        )

    def metrics(self):
        return self._call(self.user.Metrics, Empty())

    # =========================================================
    # Parsers
    # =========================================================

    def me(self) -> Dict[str, Any]:
        res = self._call(self.auth.Me, Empty())
        return {"username": res.username, "full_access": res.full_access, "owner": res.owner,
                "permissions": list(res.permissions)}

    def logout(self) -> None:
        self.auth.Logout(Empty(), metadata=self._metadata(), timeout=self.timeout)
        self.token = None

    def revoke_sub_token(self, user_id: str) -> User:
        response = self._call(self.user.RevokeSubToken, user_pb2.UserKeyRequest(user_key=user_id))
        user = self._parse_user(response)
        for peer in user.peers:
            peer.bind_client(self)
        return user

    def list_user_access_options(self) -> List[Dict[str, Any]]:
        response = self._call(self.user.ListAccessOptions, Empty())
        return [
            {
                "name": option.name,
                "display_name": option.display_name,
                "interfaces": [
                    {"name": iface.name, "display_name": iface.display_name}
                    for iface in option.interfaces
                ],
            }
            for option in response.options
        ]

    def create_reseller(self, username: str, password: str) -> None:
        self._call(self.auth.CreateAdmin, auth_pb2.CreateAdminRequest(
            username=username, password=password
        ))

    @staticmethod
    def _parse_server(s) -> Server:
        interfaces = [
            WireGuardInterface(
                name=i.name,
                display_name=i.display_name,
                subnet=i.subnet,
                endpoint=i.endpoint,
                dns=i.dns,
                port=i.port,
                created_at=i.created_at,
                public_key=i.public_key,
            )
            for i in s.interfaces
        ]

        return Server(
            name=s.id,
            address=s.address,
            username=s.username,
            display_name=s.display_name,
            created_at=s.created_at,
            interfaces=interfaces,
        )

    @staticmethod
    def _parse_user(u) -> User:
        peers = [
            PeerState(
                server_id=p.server_id,
                interface=p.interface,
                allowed_address=p.allowed_address,
                private_key=p.private_key,
                endpoint_address=p.endpoint_address,
                interface_public_key=p.interface_public_key,
                dns=p.dns,
                mtu=p.mtu,
                persistent_keepalive=p.persistent_keepalive if p.HasField("persistent_keepalive") else None,
            )
            for p in u.peers
        ]

        return User(
            user_key=u.user_key,
            sub_token=u.sub_token,
            social_id=u.social_id,
            active=u.active,
            traffic_limit=u.traffic_limit,
            usage=u.usage,
            total_usage=u.total_usage,
            on_hold_seconds=u.on_hold_seconds,
            hold_started_at=u.hold_started_at,
            fixed_expires_at=u.fixed_expires_at,
            duration_seconds=u.duration_seconds,
            created_at=u.created_at,
            first_connected_at=u.first_connected_at,
            last_connected_at=u.last_connected_at,
            created_by=u.created_by,
            peers=peers,
        )
