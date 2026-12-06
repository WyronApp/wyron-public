package rest

import (
	"errors"
	"fmt"
	"net"
	"strconv"

	"github.com/wyronapp/wyron-public/golang-client/wgconfig"
)

var (
	ErrInterfaceNotFound   = errors.New("interface not found")
	ErrInterfaceMissingKey = errors.New("interface missing key")
)

type WireGuardInterface struct {
	MTU                 int    `json:"mtu,omitempty"`
	PersistentKeepalive *int   `json:"persistent_keepalive,omitempty"`
	MirrorSourceServer  string `json:"mirror_source_server,omitempty"`
	MirrorStatus        string `json:"mirror_status,omitempty"`
	MirrorRemoving      bool   `json:"mirror_removing,omitempty"`
	Name                string `json:"name"`
	DisplayName         string `json:"display_name,omitempty"`
	Subnet              string `json:"subnet,omitempty"`
	Endpoint            string `json:"endpoint,omitempty"`
	DNS                 string `json:"dns,omitempty"`
	Port                int    `json:"port,omitempty"`
	CreatedAt           int64  `json:"created_at,omitempty"`
	PublicKey           string `json:"public_key,omitempty"`
}

type Server struct {
	Kind        string               `json:"kind,omitempty"`
	NodeStatus  string               `json:"node_status,omitempty"`
	Name        string               `json:"name"`
	Address     string               `json:"address"`
	Username    string               `json:"username"`
	DisplayName string               `json:"display_name,omitempty"`
	CreatedAt   int64                `json:"created_at,omitempty"`
	Interfaces  []WireGuardInterface `json:"interfaces,omitempty"`
}

type User struct {
	UserKey          string      `json:"user_key"`
	SubToken         string      `json:"sub_token"`
	SocialID         int64       `json:"social_id"`
	Active           bool        `json:"active"`
	TrafficLimit     uint64      `json:"traffic_limit"`
	Usage            uint64      `json:"usage"`
	TotalUsage       uint64      `json:"total_usage"`
	OnHoldSeconds    int         `json:"on_hold_seconds"`
	HoldStartedAt    int64       `json:"hold_started_at"`
	FixedExpiresAt   int64       `json:"fixed_expires_at"`
	DurationSeconds  int64       `json:"duration_seconds"`
	CreatedAt        int64       `json:"created_at"`
	FirstConnectedAt int64       `json:"first_connected_at"`
	LastConnectedAt  int64       `json:"last_connected_at"`
	CreatedBy        string      `json:"created_by"`
	Peers            []PeerState `json:"peers,omitempty"`
}

type PeerState struct {
	ServerDisplayName    string `json:"server_display_name,omitempty"`
	InterfaceDisplayName string `json:"interface_display_name,omitempty"`
	ServerID             string `json:"server_id"`
	Interface            string `json:"interface"`
	AllowedAddress       string `json:"allowed_address"`
	PrivateKey           string `json:"private_key,omitempty"`
	EndpointAddress      string `json:"endpoint_address,omitempty"`
	InterfacePublicKey   string `json:"interface_public_key,omitempty"`
	DNS                  string `json:"dns,omitempty"`
	MTU                  int    `json:"mtu,omitempty"`
	PersistentKeepalive  *int   `json:"persistent_keepalive,omitempty"`
}

func (p PeerState) GenerateConfig(srv *Server) (string, error) {
	if p.PrivateKey == "" {
		return "", ErrInterfaceMissingKey
	}

	if p.EndpointAddress != "" && p.InterfacePublicKey != "" {
		return wgconfig.Generate(p.AllowedAddress, p.PrivateKey, p.DNS, p.EndpointAddress, p.InterfacePublicKey, p.MTU, p.PersistentKeepalive), nil
	}
	if srv == nil {
		return "", ErrInterfaceNotFound
	}

	var iface *WireGuardInterface
	for i := range srv.Interfaces {
		if srv.Interfaces[i].Name == p.Interface {
			iface = &srv.Interfaces[i]
			break
		}
	}
	if iface == nil {
		return "", fmt.Errorf("%w: %s", ErrInterfaceNotFound, p.Interface)
	}
	if iface.Endpoint == "" || iface.PublicKey == "" || iface.Port == 0 {
		return "", ErrInterfaceMissingKey
	}

	endpoint := net.JoinHostPort(iface.Endpoint, strconv.Itoa(iface.Port))

	return wgconfig.Generate(p.AllowedAddress, p.PrivateKey, iface.DNS, endpoint, iface.PublicKey, iface.MTU, iface.PersistentKeepalive), nil
}
