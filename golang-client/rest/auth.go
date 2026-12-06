package rest

import "net/url"

type SessionUser struct {
	Owner       bool     `json:"owner"`
	Username    string   `json:"user"`
	FullAccess  bool     `json:"full_access"`
	Permissions []string `json:"permissions"`
}

type AccessOption struct {
	Name        string            `json:"name"`
	DisplayName string            `json:"display_name"`
	Interfaces  []AccessInterface `json:"interfaces"`
}

type AccessInterface struct {
	Name        string `json:"name"`
	DisplayName string `json:"display_name"`
}

func (c *Client) Me() (SessionUser, error) {
	var out SessionUser
	err := c.requestJSON("GET", "/auth/me", nil, nil, &out)
	return out, err
}

func (c *Client) Logout() error {
	c.loginMu.Lock()
	defer c.loginMu.Unlock()

	err := c.requestJSON("POST", "/auth/logout", nil, nil, nil)
	if err == nil {
		c.setToken("")
	}

	return err
}

func (c *Client) CreateReseller(username, password string) error {
	body := map[string]string{"username": username, "password": password}
	return c.requestJSON("POST", "/auth/create-admin", nil, body, nil)
}

func (c *Client) ListUserAccessOptions() ([]AccessOption, error) {
	var out struct {
		Data []AccessOption `json:"data"`
	}
	err := c.requestJSON("GET", "/user-access-options", nil, nil, &out)

	return out.Data, err
}

type AccountMutationResult struct {
	ReconcilePending bool     `json:"reconcile_pending"`
	DeletedUsers     int      `json:"deleted_users"`
	FailedUsers      []string `json:"failed_users"`
}

func (c *Client) DeleteReseller(username, confirmation string, deleteUsers bool) (AccountMutationResult, error) {
	body := struct {
		Confirmation string `json:"confirmation"`
		DeleteUsers  bool   `json:"delete_users"`
	}{Confirmation: confirmation, DeleteUsers: deleteUsers}
	var result AccountMutationResult
	err := c.requestJSON("DELETE", "/auth/accounts/"+url.PathEscape(username), nil, body, &result)

	return result, err
}

func (c *Client) ResetResellerQuota(username string) (AccountMutationResult, error) {
	var result AccountMutationResult
	err := c.requestJSON("POST", "/auth/accounts/"+url.PathEscape(username)+"/reset-quota", nil, nil, &result)

	return result, err
}

type PanelAccount struct {
	Username      string   `json:"username"`
	Permissions   []string `json:"permissions"`
	Reseller      bool     `json:"reseller"`
	Active        bool     `json:"active"`
	CreatedAt     int64    `json:"created_at"`
	TrafficPolicy string   `json:"traffic_policy"`
}

type AccountUsage struct {
	Raw       uint64 `json:"raw"`
	Charged   uint64 `json:"charged"`
	QuotaUsed uint64 `json:"quota_used"`
}

type Accounts struct {
	Accounts    []PanelAccount          `json:"accounts"`
	Permissions []string                `json:"permissions"`
	Usage       map[string]AccountUsage `json:"usage"`
}

func (c *Client) ListAccounts() (Accounts, error) {
	var out Accounts
	err := c.requestJSON("GET", "/auth/accounts", nil, nil, &out)

	return out, err
}

func (c *Client) UpdateAccount(username string, changes map[string]any) (AccountMutationResult, error) {
	var out AccountMutationResult
	err := c.requestJSON("PATCH", "/auth/accounts/"+url.PathEscape(username), nil, changes, &out)

	return out, err
}

func (c *Client) ChangePassword(current, next string) error {
	body := map[string]string{"current_password": current, "new_password": next}
	if err := c.requestJSON("POST", "/auth/password", nil, body, nil); err != nil {
		return err
	}

	c.setToken("")

	return nil
}
