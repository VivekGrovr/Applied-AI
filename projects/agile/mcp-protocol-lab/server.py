
"""
Classroom Shop - MCP Server

This program creates a fictional online shop.

Students can use the shop to:
1. See available products.
2. View their shopping cart.
3. Add products to the cart.
4. Remove products from the cart.
5. Empty the shopping cart.

The shop also provides:
- A shop policy (MCP Resource).
- A budget shopping template (MCP Prompt).

Important:
- No real money is used.
- No real purchases are made.
- The cart is temporary.

Run this file using:
    python server.py
"""


# --------------------------------------------------
# STEP 1: Import the libraries
# --------------------------------------------------

from typing import Annotated
from pydantic import Field

from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError


# --------------------------------------------------
# STEP 2: Create the MCP server
# --------------------------------------------------

# This creates a server named "Classroom Shop".
# The AI client connects to this server to use its tools.

mcp = MCPServer("Classroom Shop")


# --------------------------------------------------
# STEP 3: Create the shop's product catalog
# --------------------------------------------------

# A dictionary stores the products available in our shop.
#
# Each product has:
# - A SKU (unique product code)
# - A name
# - A price in cents
# - A stock limit
#
# Example:
# 1200 cents = $12.00

PRODUCTS = {
    "MUG": {
        "name": "Campus mug",
        "price_cents": 1200,
        "stock": 8
    },

    "NOTEBOOK": {
        "name": "Notebook",
        "price_cents": 500,
        "stock": 20
    },

    "PEN": {
        "name": "Blue pen",
        "price_cents": 200,
        "stock": 30
    },

    "BAG": {
        "name": "Canvas tote bag",
        "price_cents": 1500,
        "stock": 5
    }
}


# --------------------------------------------------
# STEP 4: Create an empty shopping cart
# --------------------------------------------------

# The cart is another dictionary.
#
# It stores:
#   Product SKU : Quantity
#
# Example:
# {
#     "MUG": 2,
#     "PEN": 3
# }
#
# This means the cart contains:
# 2 mugs and 3 pens.

shopping_cart = {}


# --------------------------------------------------
# STEP 5: Set rules for quantities
# --------------------------------------------------

# A student must enter a whole number from 1 to 20.
#
# Examples:
# 1  = valid
# 5  = valid
# 0  = invalid
# -2 = invalid
# 2.5 = invalid

Quantity = Annotated[
    int,
    Field(strict=True, ge=1, le=20)
]


# --------------------------------------------------
# STEP 6: Find a product using its SKU
# --------------------------------------------------

def find_product(sku: str):
    """Find a product in the shop using its SKU."""

    # Remove extra spaces and convert to uppercase.
    product_code = sku.strip().upper()

    # Check whether the product exists.
    if product_code not in PRODUCTS:
        raise ToolError(
            f"Product {product_code} does not exist. "
            "Use list_products to see available products."
        )

    # Get information about the product.
    product_information = PRODUCTS[product_code]

    return product_code, product_information


# --------------------------------------------------
# STEP 7: Calculate the shopping cart
# --------------------------------------------------

def calculate_cart():
    """Calculate cart items, quantities, and subtotal."""

    cart_items = []
    subtotal = 0
    total_quantity = 0

    # Go through every product in the shopping cart.
    for product_code in sorted(shopping_cart):

        quantity = shopping_cart[product_code]

        # Find product information.
        product_information = PRODUCTS[product_code]

        product_name = product_information["name"]
        unit_price = product_information["price_cents"]

        # Calculate the total price for this product.
        line_total = quantity * unit_price

        # Add the price to the cart subtotal.
        subtotal = subtotal + line_total

        # Count the total number of items.
        total_quantity = total_quantity + quantity

        # Store this product's cart information.
        cart_item = {
            "sku": product_code,
            "name": product_name,
            "quantity": quantity,
            "unit_price_cents": unit_price,
            "line_total_cents": line_total
        }

        cart_items.append(cart_item)

    # Convert cents into dollars for display.
    subtotal_dollars = subtotal / 100

    # Return the full shopping cart information.
    return {
        "items": cart_items,
        "item_count": total_quantity,
        "subtotal_cents": subtotal,
        "currency": "USD",
        "subtotal_display": f"${subtotal_dollars:.2f}",
        "note": (
            "Fictional cart. Tax and shipping excluded. "
            "No order or payment."
        )
    }


# --------------------------------------------------
# STEP 8: MCP Tool - List available products
# --------------------------------------------------

@mcp.tool()
def list_products() -> dict:
    """
    Show all products available in the classroom shop.

    This tool only reads information.
    It does not change the cart.
    """

    product_list = []

    # Go through the product catalog.
    for product_code, product_info in PRODUCTS.items():

        # Create a dictionary for each product.
        product = {
            "sku": product_code,
            "name": product_info["name"],
            "price_cents": product_info["price_cents"],
            "stock": product_info["stock"]
        }

        product_list.append(product)

    return {
        "products": product_list,
        "currency": "USD",
        "note": (
            "Stock is a classroom limit, "
            "not a reservation."
        )
    }


# --------------------------------------------------
# STEP 9: MCP Tool - View shopping cart
# --------------------------------------------------

@mcp.tool()
def get_cart() -> dict:
    """
    Show the current shopping cart.

    This tool only reads information.
    It does not add or remove anything.
    """

    return calculate_cart()


# --------------------------------------------------
# STEP 10: MCP Tool - Add products to cart
# --------------------------------------------------

@mcp.tool()
def add_to_cart(sku: str, quantity: Quantity) -> dict:
    """
    Add a product to the shopping cart.

    If the product is already in the cart,
    the new quantity is added to the old quantity.

    This changes the shopping cart.
    It does not place an order.
    """

    # Find the product.
    product_code, product_info = find_product(sku)

    # Check how many are already in the cart.
    current_quantity = shopping_cart.get(product_code, 0)

    # Calculate the new total quantity.
    new_quantity = current_quantity + quantity

    # Find the product's stock limit.
    stock_limit = product_info["stock"]

    # Stop if the student requests too many.
    if new_quantity > stock_limit:
        raise ToolError(
            f"Only {stock_limit} units of "
            f"{product_code} are allowed in the cart."
        )

    # Update the cart.
    shopping_cart[product_code] = new_quantity

    # Return the updated cart.
    return calculate_cart()


# --------------------------------------------------
# STEP 11: MCP Tool - Remove products from cart
# --------------------------------------------------

@mcp.tool()
def remove_from_cart(sku: str, quantity: Quantity) -> dict:
    """
    Remove a quantity of a product from the cart.

    Students cannot remove more items than
    they currently have in the cart.
    """

    # Check whether the product exists.
    product_code, product_info = find_product(sku)

    # Find how many are currently in the cart.
    current_quantity = shopping_cart.get(product_code, 0)

    # Check if the student is removing too many.
    if quantity > current_quantity:
        raise ToolError(
            f"You have {current_quantity} units of "
            f"{product_code} in your cart. "
            f"You cannot remove {quantity}."
        )

    # If removing all units, delete the product.
    if quantity == current_quantity:
        shopping_cart.pop(product_code)

    # Otherwise, subtract the requested quantity.
    else:
        shopping_cart[product_code] = (
            current_quantity - quantity
        )

    # Return the updated cart.
    return calculate_cart()


# --------------------------------------------------
# STEP 12: MCP Tool - Empty the shopping cart
# --------------------------------------------------

@mcp.tool()
def clear_cart() -> dict:
    """
    Remove all products from the shopping cart.

    This changes the shopping cart.
    """

    shopping_cart.clear()

    return calculate_cart()


# --------------------------------------------------
# STEP 13: MCP Resource - Shop policy
# --------------------------------------------------

# MCP Resources provide information that a client
# can read when needed.
#
# This resource explains the classroom shop rules.

@mcp.resource("shop://policy")
def shop_policy() -> str:
    """Return information about the classroom shop."""

    return (
        "This is a fictional classroom shop. "
        "All prices are in US dollars. "
        "Tax and shipping are not included. "
        "There is no real checkout or payment system. "
        "No real inventory is reserved. "
        "The shopping cart resets when the server stops."
    )


# --------------------------------------------------
# STEP 14: MCP Prompt - Budget shopping
# --------------------------------------------------

# MCP Prompts are reusable instructions.
#
# The student enters a budget, and the server
# creates a shopping instruction using that budget.

@mcp.prompt()
def budget_shopping(budget: str) -> str:
    """Create a shopping prompt for a given budget."""

    prompt_text = (
        f"Help me choose products within a budget "
        f"of {budget} USD. "
        "First, list the available products. "
        "Then check my shopping cart. "
        "Suggest products that fit my budget. "
        "Ask me which products I want to add. "
        "Do not assume I want to purchase anything."
    )

    return prompt_text


# --------------------------------------------------
# STEP 15: Start the MCP server
# --------------------------------------------------

if __name__ == "__main__":

    # Start the server using standard input/output.
    #
    # The client communicates with this server
    # using MCP messages.
    #
    # Do not use print() for debugging here because
    # standard output is used for MCP communication.

    mcp.run(transport="stdio")
