# Serverless MCP Server on AWS with Terraform

A serverless MCP (Model Context Protocol) server on AWS that exposes a DynamoDB car inventory through API Gateway and Lambda, secured with IAM authentication. Designed to be consumed by AI coding assistants (like Kiro CLI) via [mcp-proxy-for-aws](https://github.com/aws/mcp-proxy-for-aws).

> **Didactic notice:** This project was developed as a practical example to accompany a blog post. The architecture decisions made here were chosen to meet an educational objective — they illustrate concepts clearly, not necessarily in the most production-ready way. Feel free to draw inspiration from these ideas, but remember to evaluate the limitations and constraints of your own business before adopting any of them. This project is released under the [MIT License](./LICENSE): you are free to copy, modify, and use it as you wish, but it comes with no warranties and the author takes no responsibility for its use in any environment.

---

## Architecture

```
Kiro CLI → mcp-proxy-for-aws (SigV4) → API Gateway (IAM Auth) → Lambda → DynamoDB
```

- **API Gateway HTTP API** with `AWS_IAM` authorization on `POST /mcp`
- **Lambda** (Python 3.12) implements MCP Streamable HTTP transport (JSON-RPC 2.0)
- **DynamoDB** stores car inventory with a GSI on `body_type`

## MCP Tools

| Tool | Description |
|------|-------------|
| `search_cars_by_type` | Search available cars by body type (sedan, suv, minivan, truck, hatchback, coupe) |
| `get_all_available_cars` | Get all available cars from inventory |
| `get_car_details` | Get detailed info about a specific car by ID |

## Project Structure

```
├── infrastructure/
│   ├── variables.tf
│   ├── locals.tf
│   ├── outputs.tf
│   ├── aws_dynamodb.tf
│   ├── aws_iam.tf
│   ├── aws_lambda.tf
│   ├── aws_apigateway.tf
│   └── src/lambda/index.py
├── environments/dev/
│   ├── config.tf
│   ├── main.tf
│   ├── backend.hcl.example
│   └── terraform.tfvars.example
├── seed/
│   └── seed_cars.sh
├── test/
│   └── .kiro/
│       ├── agents/cars-agent.json
│       └── settings/mcp.json
├── .gitignore
├── LICENSE
└── README.md
```

## Prerequisites

- [AWS CLI](https://docs.aws.amazon.com/cli/latest/userguide/getting-started-install.html) configured with a profile
- [Terraform](https://developer.hashicorp.com/terraform/install) >= 1.0
- [uv](https://docs.astral.sh/uv/getting-started/installation/) (for mcp-proxy-for-aws)
- [Kiro CLI](https://kiro.dev/docs/cli/)

## Deployment

```bash
cd environments/dev

# Configure backend and variables
cp backend.hcl.example backend.hcl    # Edit with your values
cp terraform.tfvars.example terraform.tfvars  # Edit with your values

# Deploy
terraform init -backend-config=backend.hcl
terraform plan -out=tfplan
terraform apply tfplan
```

## Seed the Database

```bash
export AWS_PROFILE=your-profile
chmod +x seed/seed_cars.sh
./seed/seed_cars.sh
```

## IAM Access

Add this policy to the IAM identity that will invoke the MCP server:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "execute-api:Invoke",
      "Resource": "arn:aws:execute-api:<region>:<account-id>:<api-id>/*"
    }
  ]
}
```

The `api-id` is output by Terraform.

---

## Testing with Kiro CLI

The `test/` folder contains a pre-configured Kiro CLI workspace with the MCP server and a custom agent ready to use.

Open **two terminals side by side** to compare the behavior with and without valid AWS credentials.

### Terminal 1: With valid credentials

```bash
# Authenticate with AWS SSO (if using SSO)
aws sso login --sso-session your-session-name

# Set the profile that has execute-api:Invoke permission
export AWS_PROFILE=your-aws-profile

# Navigate to the test folder
cd test/

# Start Kiro CLI with the cars agent
kiro-cli chat --agent cars-agent

# Check available tools — expect 4 tools (read + 3 MCP tools)
/tools

# Ask a question that uses the MCP server
Show me all available SUVs
```

Expected `/tools` output: 4 tools — `read` (built-in) + `get_all_available_cars`, `get_car_details`, `search_cars_by_type` (MCP).

Expected query result: Kiro calls `search_cars_by_type` and returns real data from DynamoDB (Ford Explorer, Toyota RAV4, Chevrolet Tahoe).

### Terminal 2: Without credentials (authentication failure)

```bash
# Do NOT export AWS_PROFILE
# Do NOT run aws sso login
# Make sure there are no default credentials configured

cd test/

# Start Kiro CLI with the cars agent
kiro-cli chat --agent cars-agent

# Check available tools — expect only 1 tool (read)
/tools

# Try a query
Show me available sedans
```

Expected `/tools` output: only 1 tool — `read` (built-in). The MCP tools are **not loaded** because `mcp-proxy-for-aws` failed to start without valid AWS credentials.

Expected query result: The agent cannot access the inventory and reports that the MCP tools are unavailable.

### Why this happens

Without valid AWS credentials, `mcp-proxy-for-aws` cannot initialize (it needs credentials to sign requests with SigV4). When the proxy fails to start, Kiro CLI cannot connect to the MCP server, so the tools simply don't appear. This is a transport-layer protection — the agent never even sees the tools, let alone tries to call them.

> **Alternative:** You can also start a regular session with `kiro-cli chat` and switch to the agent mid-conversation using `/agent swap`, then select `cars-agent` from the list.

This confirms that IAM authentication is working correctly — only callers with valid AWS credentials and the `execute-api:Invoke` permission can access the MCP server.

---

## How It Works

1. Kiro CLI sends the user message to the language model
2. The model decides to call an MCP tool (e.g., `search_cars_by_type`)
3. Kiro CLI forwards the tool call to `mcp-proxy-for-aws`
4. The proxy signs the request with SigV4 using credentials from `AWS_PROFILE`
5. API Gateway validates the SigV4 signature and checks IAM permissions
6. Lambda processes the MCP request and queries DynamoDB
7. Results return through the chain back to Kiro CLI

---

## About the Author

This project is part of a series of didactic content published on my blog. If you'd like to read the full explanation, architecture breakdown, and step-by-step walkthrough that accompanies this repository, visit:

- **English:** [https://medium.com/@biagolini](https://medium.com/@biagolini)
- **Portuguese:** [https://builder.aws.com/community/@cbiagolini](https://builder.aws.com/community/@cbiagolini)
