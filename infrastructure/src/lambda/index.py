import json
import os
import boto3
from decimal import Decimal

TABLE_NAME = os.environ["TABLE_NAME"]
dynamodb = boto3.resource("dynamodb")
table = dynamodb.Table(TABLE_NAME)

TOOLS = [
    {
        "name": "search_cars_by_type",
        "description": "Search available cars by body type. Valid types: sedan, suv, minivan, truck, hatchback, coupe.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "body_type": {
                    "type": "string",
                    "description": "Car body type to search for",
                }
            },
            "required": ["body_type"],
        },
    },
    {
        "name": "get_all_available_cars",
        "description": "Get all available cars from the inventory. Use when the customer has general preferences without specifying a body type.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "get_car_details",
        "description": "Get detailed information about a specific car by its ID.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "car_id": {
                    "type": "string",
                    "description": "The unique car identifier",
                }
            },
            "required": ["car_id"],
        },
    },
]


class DecimalEncoder(json.JSONEncoder):
    def default(self, o):
        if isinstance(o, Decimal):
            return int(o) if o % 1 == 0 else float(o)
        return super().default(o)


def search_cars_by_type(body_type):
    resp = table.query(
        IndexName="body-type-index",
        KeyConditionExpression="body_type = :bt",
        FilterExpression="available = :av",
        ExpressionAttributeValues={":bt": body_type.lower(), ":av": "yes"},
    )
    return resp.get("Items", [])


def get_all_available_cars():
    resp = table.scan(
        FilterExpression="available = :av",
        ExpressionAttributeValues={":av": "yes"},
    )
    return resp.get("Items", [])


def get_car_details(car_id):
    resp = table.get_item(Key={"car_id": car_id})
    return resp.get("Item")


def handle_initialize(req_id):
    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": {
            "protocolVersion": "2025-03-26",
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "cars-mcp-server", "version": "1.0.0"},
        },
    }


def handle_tools_list(req_id):
    return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}}


def handle_tools_call(req_id, params):
    tool_name = params.get("name")
    arguments = params.get("arguments", {})

    if tool_name == "search_cars_by_type":
        result = search_cars_by_type(arguments["body_type"])
    elif tool_name == "get_all_available_cars":
        result = get_all_available_cars()
    elif tool_name == "get_car_details":
        result = get_car_details(arguments["car_id"])
    else:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Unknown tool: {tool_name}"},
        }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "result": {
            "content": [{"type": "text", "text": json.dumps(result, cls=DecimalEncoder)}]
        },
    }


def handle_request(body):
    method = body.get("method")
    req_id = body.get("id")
    params = body.get("params", {})

    if method == "initialize":
        return handle_initialize(req_id)
    elif method == "notifications/initialized":
        return None
    elif method == "tools/list":
        return handle_tools_list(req_id)
    elif method == "tools/call":
        return handle_tools_call(req_id, params)
    elif method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    else:
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "error": {"code": -32601, "message": f"Method not found: {method}"},
        }


def handler(event, context):
    body = json.loads(event.get("body", "{}"))

    if isinstance(body, list):
        responses = [r for req in body if (r := handle_request(req))]
        result = responses if len(responses) > 1 else responses[0] if responses else ""
    else:
        result = handle_request(body)

    if result is None:
        return {"statusCode": 202, "body": ""}

    return {
        "statusCode": 200,
        "headers": {"Content-Type": "application/json"},
        "body": json.dumps(result, cls=DecimalEncoder),
    }
