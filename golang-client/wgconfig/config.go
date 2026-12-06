package wgconfig

import (
	"fmt"
	"strings"
)

func Generate(address, privateKey, dns, endpoint, publicKey string, mtu int, keepalive *int) string {
	var config strings.Builder
	fmt.Fprintf(&config, "[Interface]\nAddress = %s\nPrivateKey = %s\n", address, privateKey)
	if dns != "" {
		fmt.Fprintf(&config, "DNS = %s\n", dns)
	}

	if mtu > 0 {
		fmt.Fprintf(&config, "MTU = %d\n", mtu)
	}

	fmt.Fprintf(&config, "\n[Peer]\nAllowedIPs = 0.0.0.0/0\nEndpoint = %s\nPublicKey = %s\n", endpoint, publicKey)
	if keepalive != nil {
		fmt.Fprintf(&config, "PersistentKeepalive = %d\n", *keepalive)
	}

	return config.String()
}
