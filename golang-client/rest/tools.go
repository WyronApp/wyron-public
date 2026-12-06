package rest

import (
	"net/url"
	"time"
)

type UsageEvent struct {
	At        time.Time `json:"at"`
	Admin     string    `json:"admin"`
	Server    string    `json:"server"`
	Interface string    `json:"interface"`
	Bytes     uint64    `json:"bytes"`
	Charged   uint64    `json:"charged"`
}

type UsageHistory struct {
	Events      []UsageEvent `json:"events"`
	StepSeconds int64        `json:"step_seconds"`
}

type LogEvent struct {
	Time    time.Time `json:"time"`
	Level   string    `json:"level"`
	Message string    `json:"message"`
	Server  string    `json:"server"`
}

func (c *Client) UsageHistory(filters url.Values) (UsageHistory, error) {
	var out UsageHistory
	err := c.requestJSON("GET", "/tools/usage", filters, nil, &out)

	return out, err
}

func (c *Client) PanelLogs(filters url.Values) ([]LogEvent, error) {
	var out []LogEvent
	err := c.requestJSON("GET", "/tools/logs", filters, nil, &out)

	return out, err
}
