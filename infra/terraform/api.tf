# The page and its addresses. Everything but the empty page needs a sign-in.
locals {
  routes = ["GET /claims", "POST /claims", "GET /claims/{id}", "POST /claims/{id}/submit", "POST /claims/{id}/decision"]
}

resource "aws_apigatewayv2_integration" "web" {
  api_id                 = aws_apigatewayv2_api.web.id
  integration_type       = "AWS_PROXY"
  integration_uri        = aws_lambda_function.step["api"].invoke_arn
  payload_format_version = "2.0"
}

resource "aws_lambda_permission" "web" {
  function_name = aws_lambda_function.step["api"].function_name
  action        = "lambda:InvokeFunction"
  principal     = "apigateway.amazonaws.com"
  source_arn    = "${aws_apigatewayv2_api.web.execution_arn}/*"
}

resource "aws_apigatewayv2_authorizer" "signed_in" {
  api_id           = aws_apigatewayv2_api.web.id
  name             = "signed-in"
  authorizer_type  = "JWT"
  identity_sources = ["$request.header.Authorization"]

  jwt_configuration {
    audience = [aws_cognito_user_pool_client.page.id]
    issuer   = "https://${aws_cognito_user_pool.people.endpoint}"
  }
}

resource "aws_apigatewayv2_route" "page" {
  api_id    = aws_apigatewayv2_api.web.id
  route_key = "GET /"
  target    = "integrations/${aws_apigatewayv2_integration.web.id}"
}

resource "aws_apigatewayv2_route" "claims" {
  for_each           = toset(local.routes)
  api_id             = aws_apigatewayv2_api.web.id
  route_key          = each.key
  target             = "integrations/${aws_apigatewayv2_integration.web.id}"
  authorization_type = "JWT"
  authorizer_id      = aws_apigatewayv2_authorizer.signed_in.id
}

resource "aws_apigatewayv2_stage" "live" {
  api_id      = aws_apigatewayv2_api.web.id
  name        = "$default"
  auto_deploy = true

  default_route_settings {
    throttling_burst_limit = 20
    throttling_rate_limit  = 10
  }
}

resource "aws_s3_bucket_cors_configuration" "files" {
  bucket = aws_s3_bucket.files.id

  cors_rule {
    allowed_origins = [aws_apigatewayv2_api.web.api_endpoint]
    allowed_methods = ["GET", "PUT"]
    allowed_headers = ["*"]
  }
}

output "page_address" { value = aws_apigatewayv2_api.web.api_endpoint }
output "people_id" { value = aws_cognito_user_pool.people.id }
output "bucket_name" { value = aws_s3_bucket.files.id }
