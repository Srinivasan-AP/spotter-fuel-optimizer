import os, requests
class RoutingError(Exception): pass
class OpenRouteService:
    """One driving-car Directions v2 GeoJSON request per optimization."""
    def __init__(self, api_key=None, base_url=None, session=None):
        self.api_key=api_key if api_key is not None else os.getenv("ORS_API_KEY","")
        self.base_url=(base_url or os.getenv("ORS_BASE_URL","https://api.heigit.org/openrouteservice")).rstrip("/")
        self.session=session or requests
    def route(self, start_lonlat, end_lonlat):
        if not self.api_key: raise RoutingError("ORS_API_KEY is required for route calculation")
        url=f"{self.base_url}/v2/directions/driving-car/geojson"
        try:
            response=self.session.post(url,headers={"Authorization":self.api_key,"Content-Type":"application/json"},json={"coordinates":[list(start_lonlat),list(end_lonlat)]},timeout=(5,30))
            response.raise_for_status(); data=response.json()
        except requests.RequestException as exc: raise RoutingError("Routing provider request failed") from exc
        except ValueError as exc: raise RoutingError("Routing provider returned invalid JSON") from exc
        try:
            feature=data["features"][0]; coords=feature["geometry"]["coordinates"]; props=feature["properties"]; summary=props["summary"]
            if feature["geometry"]["type"] != "LineString" or len(coords)<2: raise KeyError
            return {"geometry":{"type":"LineString","coordinates":coords},"distance_meters":float(summary["distance"]),"duration_seconds":float(summary["duration"]),"attribution":data.get("metadata",{}).get("attribution","© openrouteservice by HeiGIT | Map data © OpenStreetMap contributors")}
        except (KeyError,IndexError,TypeError,ValueError) as exc: raise RoutingError("Routing provider response is missing route geometry or summary") from exc
