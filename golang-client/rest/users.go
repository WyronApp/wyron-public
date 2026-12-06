package rest

import (
	"net/url"
	"strconv"
)

type ListUsersOptions struct {
	Owner    string
	SocialID *int64
	Status   string
	Search   string
	Limit    int
	Skip     int
	Sort     string
	Order    string
}

func (c *Client) ListUsers(opt ListUsersOptions) ([]User, error) {
	if opt.Limit == 0 {
		opt.Limit = 50
	}
	if opt.Sort == "" {
		opt.Sort = "created_at"
	}
	if opt.Order == "" {
		opt.Order = "desc"
	}

	q := url.Values{}
	q.Set("limit", strconv.Itoa(opt.Limit))
	q.Set("skip", strconv.Itoa(opt.Skip))
	q.Set("sort", opt.Sort)
	q.Set("order", opt.Order)
	if opt.Owner != "" {
		q.Set("owner", opt.Owner)
	}
	if opt.SocialID != nil {
		q.Set("social_id", strconv.FormatInt(*opt.SocialID, 10))
	}
	if opt.Status != "" {
		q.Set("status", opt.Status)
	}
	if opt.Search != "" {
		q.Set("search", opt.Search)
	}

	var out struct {
		Result []User `json:"result"`
	}
	err := c.requestJSON("GET", "/users", q, nil, &out)
	return out.Result, err
}

func (c *Client) GetUser(userID string) (User, error) {
	var out struct {
		Result User `json:"result"`
	}
	err := c.requestJSON("GET", "/users/"+url.PathEscape(userID), nil, nil, &out)
	return out.Result, err
}

func (c *Client) CreateUser(payload map[string]any) (User, error) {
	var out struct {
		Result User `json:"result"`
	}
	err := c.requestJSON("POST", "/users", nil, payload, &out)
	return out.Result, err
}

func (c *Client) EditUser(userID string, payload map[string]any) (User, error) {
	var out struct {
		Result User `json:"result"`
	}
	err := c.requestJSON("PATCH", "/users/"+url.PathEscape(userID), nil, payload, &out)
	return out.Result, err
}

func (c *Client) DeleteUser(userID string) (map[string]any, error) {
	var out map[string]any
	err := c.requestJSON("DELETE", "/users/"+url.PathEscape(userID), nil, nil, &out)
	return out, err
}

func (c *Client) EnableUser(userID string) (map[string]any, error) {
	var out map[string]any
	err := c.requestJSON("POST", "/users/"+url.PathEscape(userID)+"/enable", nil, nil, &out)
	return out, err
}

func (c *Client) DisableUser(userID string) (map[string]any, error) {
	var out map[string]any
	err := c.requestJSON("POST", "/users/"+url.PathEscape(userID)+"/disable", nil, nil, &out)
	return out, err
}

func (c *Client) ResetUsage(userID string) (map[string]any, error) {
	var out map[string]any
	err := c.requestJSON("POST", "/users/"+url.PathEscape(userID)+"/reset-usage", nil, nil, &out)
	return out, err
}

func (c *Client) Metrics() (map[string]any, error) {
	var out map[string]any
	err := c.requestJSON("GET", "/users/metrics", nil, nil, &out)
	return out, err
}

func (c *Client) RevokeSubToken(userID string) (User, error) {
	var out struct {
		Result User `json:"result"`
	}
	err := c.requestJSON("POST", "/users/"+url.PathEscape(userID)+"/revoke-sub", nil, nil, &out)

	return out.Result, err
}

func (c *Client) ListUserOwners() ([]string, error) {
	var out struct {
		Owners []string `json:"owners"`
	}
	err := c.requestJSON("GET", "/users/owners", nil, nil, &out)

	return out.Owners, err
}
