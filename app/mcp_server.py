from mcp.server.fastmcp import FastMCP

# Create a FastMCP server
mcp = FastMCP("logistics_server")

@mcp.tool()
def get_carrier_status(carrier: str, tracking_id: str) -> str:
    """Gets the active delivery status and delays for a carrier and tracking ID.
    
    Args:
        carrier: The shipment carrier name (e.g. FedEx, UPS, DHL).
        tracking_id: The shipment tracking identifier.
    """
    carrier_lower = carrier.lower()
    if "fedex" in carrier_lower:
        return f"Carrier: FedEx | Tracking: {tracking_id} | Status: DELAYED | Reason: Weather disruption at Memphis hub | Est. delay: 180 minutes."
    elif "ups" in carrier_lower:
        return f"Carrier: UPS | Tracking: {tracking_id} | Status: DELAYED | Reason: Train derailment | Est. delay: 240 minutes."
    elif "dhl" in carrier_lower:
        return f"Carrier: DHL | Tracking: {tracking_id} | Status: ON_TIME | Reason: None | Est. delay: 0 minutes."
    return f"Carrier: {carrier} | Tracking: {tracking_id} | Status: DELAYED | Reason: High volume congestion | Est. delay: 60 minutes."

@mcp.tool()
def get_alternative_routes(origin: str, destination: str, current_delay_minutes: int) -> str:
    """Calculates alternate routing paths to bypass cargo delays.
    
    Args:
        origin: The start location city/region.
        destination: The destination city/region.
        current_delay_minutes: The current delay on the standard path in minutes.
    """
    if current_delay_minutes <= 0:
        return f"Standard route from {origin} to {destination} is optimal. No changes recommended."
        
    alt1 = f"Route B (Interstate bypass via northern highway): Adds 35 miles, estimated transit: 45 minutes extra (saves {current_delay_minutes - 45} minutes)."
    alt2 = f"Route C (Rail freight intermodal transfer): estimated transit: 90 minutes extra (saves {current_delay_minutes - 90} minutes)."
    return f"Alternative Routes from {origin} to {destination} bypassing {current_delay_minutes}min delay:\n1. {alt1}\n2. {alt2}"

@mcp.tool()
def get_weather_impact(route: str) -> str:
    """Checks the weather impact and road conditions for a cargo transit route.
    
    Args:
        route: The name or path of the route (e.g. 'Route B', 'Interstate 80').
    """
    route_lower = route.lower()
    if "route b" in route_lower or "northern" in route_lower:
        return f"Weather impact on {route}: Light rain, clear visibility, road construction near mile marker 45 (minor impact)."
    elif "route c" in route_lower or "rail" in route_lower:
        return f"Weather impact on {route}: Clear skies, no advisories."
    return f"Weather impact on {route}: Severe thunderstorm warning, heavy crosswinds, expected speed reduction by 20%."

if __name__ == "__main__":
    mcp.run()
