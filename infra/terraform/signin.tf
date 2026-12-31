# The web address and the sign-in. No user and no password here: they would end up in the state file.
resource "aws_apigatewayv2_api" "web" {
  name          = var.name
  protocol_type = "HTTP"
}

resource "aws_cognito_user_pool" "people" {
  name = var.name

  admin_create_user_config {
    allow_admin_create_user_only = true
  }
}

resource "aws_cognito_user_pool_domain" "login" {
  domain                = "${var.name}-${local.account}"
  user_pool_id          = aws_cognito_user_pool.people.id
  managed_login_version = 2
}

resource "aws_cognito_user_pool_client" "page" {
  name                                 = "page"
  user_pool_id                         = aws_cognito_user_pool.people.id
  generate_secret                      = false
  supported_identity_providers         = ["COGNITO"]
  allowed_oauth_flows_user_pool_client = true
  allowed_oauth_flows                  = ["code"]
  allowed_oauth_scopes                 = ["openid"]
  callback_urls                        = ["${aws_apigatewayv2_api.web.api_endpoint}/"]
}

resource "aws_cognito_managed_login_branding" "look" {
  user_pool_id                = aws_cognito_user_pool.people.id
  client_id                   = aws_cognito_user_pool_client.page.id
  use_cognito_provided_values = true
}
