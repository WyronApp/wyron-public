package wyron_client

import (
	"time"

	"github.com/wyronapp/wyron-public/golang-client/grpc"
	"github.com/wyronapp/wyron-public/golang-client/rest"
)

//goland:noinspection GoUnusedConst
const Version = "0.9.0"

//goland:noinspection GoUnusedExportedFunction
func NewRestClient(baseURL, username, password, proxyURL string, timeout time.Duration) (*rest.Client, error) {
	return rest.NewClient(baseURL, username, password, proxyURL, timeout)
}

//goland:noinspection GoUnusedExportedFunction
func NewGRPCClient(cfg grpc.Config) (*grpc.Client, error) {
	return grpc.NewClient(cfg)
}
