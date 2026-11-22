"""
FHIR Client.

This module provides a clean interface for FHIR REST API operations,
abstracting the details of FHIR networking via HTTP.
"""
import httpx
from typing import Dict, List, Any, Optional
from datetime import datetime


# Types a blank search browses. A whole-server search is not a FHIR operation.
BROWSE_RESOURCE_TYPES = ("Patient", "ImagingStudy", "ServiceRequest", "DiagnosticReport")


class FhirClient:
    """FHIR REST API client that handles communication with FHIR servers."""
    
    def __init__(self, base_url: str, api_key: Optional[str] = None):
        """Initialize FHIR client.
        
        Args:
            base_url: FHIR server base URL (e.g., "https://hackathon.siim.org/fhir")
            api_key: Optional API key for authentication (sent as apikey header)
        """
        self.base_url = base_url.rstrip('/')
        self.headers = {
            "Accept": "application/fhir+json",
            "Content-Type": "application/fhir+json"
        }
        
        if api_key:
            self.headers["apikey"] = api_key
    
    def search_resource(
        self, 
        resource_type: str = "",
        params: Optional[Dict[str, Any]] = None,
        count: int = 10,
    ) -> Dict[str, Any]:
        """Search one resource type, or the common clinical types when type is omitted.

        Results are a short list. The raw Bundle is not returned, because a
        HAPI search page is large enough to stall a browser inspector.
        """
        types = [resource_type] if resource_type else list(BROWSE_RESOURCE_TYPES)
        searches = []
        for name in types:
            query = dict(params or {})
            query.setdefault("_count", max(1, count))
            url = f"{self.base_url}/{name}"
            try:
                response = httpx.get(
                    url, headers=self.headers, params=query, timeout=30.0, verify=False, follow_redirects=True
                )
                response.raise_for_status()
            except httpx.HTTPStatusError as exc:
                searches.append({
                    "resourceType": name,
                    "error": f"{exc.response.status_code} {exc.response.text[:300]}",
                })
                continue
            searches.append(self._summarize_bundle(name, response.json()))
        return {"searches": searches}

    def _summarize_bundle(self, resource_type: str, bundle: Dict[str, Any]) -> dict:
        matches = []
        for entry in bundle.get("entry") or []:
            resource = entry.get("resource") or {}
            if not resource:
                continue
            matches.append({
                "resourceType": resource.get("resourceType", resource_type),
                "id": resource.get("id"),
                "summary": self._resource_summary(resource),
            })
        return {
            "resourceType": resource_type,
            "total": bundle.get("total", len(matches)),
            "returned": len(matches),
            "matches": matches,
        }

    def _resource_summary(self, resource: Dict[str, Any]) -> str:
        resource_type = resource.get("resourceType")
        if resource_type == "Patient":
            names = resource.get("name") or []
            if names:
                name = names[0]
                if name.get("text"):
                    return name["text"]
                given = " ".join(name.get("given") or [])
                return " ".join(part for part in (given, name.get("family")) if part)
        for key in ("description", "title"):
            if resource.get(key):
                return str(resource[key])
        code = resource.get("code") or {}
        if code.get("text"):
            return code["text"]
        for coding in code.get("coding") or []:
            if coding.get("display"):
                return coding["display"]
        text = (resource.get("text") or {}).get("div")
        if text:
            return " ".join(text.replace("<", " <").split())[:160]
        return resource.get("id") or ""
    
    def read_resource(
        self, 
        resource_type: str, 
        resource_id: str
    ) -> Dict[str, Any]:
        """Read a specific FHIR resource by ID.
        
        Args:
            resource_type: FHIR resource type (e.g., "Patient", "ImagingStudy")
            resource_id: The logical ID of the resource
        
        Returns:
            The requested FHIR resource
        
        Raises:
            httpx.HTTPStatusError: If the request fails
        """
        url = f"{self.base_url}/{resource_type}/{resource_id}"
        response = httpx.get(url, headers=self.headers, timeout=30.0, verify=False, follow_redirects=True)
        response.raise_for_status()
        return response.json()
    
    def create_resource(
        self, 
        resource: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Create a new FHIR resource or process a Bundle.
        
        Args:
            resource: The FHIR resource to create (must include "resourceType")
                     For Bundles, use type "transaction" or "batch" to process entries
        
        Returns:
            The created FHIR resource with server-assigned ID, or Bundle response
        
        Raises:
            httpx.HTTPStatusError: If the request fails
        """
        resource_type = resource.get("resourceType")
        if not resource_type:
            raise ValueError("Resource must include 'resourceType' field")
        
        # Bundles (transaction, batch) are posted to base endpoint
        if resource_type == "Bundle":
            bundle_type = resource.get("type", "").lower()
            if bundle_type in ("transaction", "batch"):
                # Transaction/batch bundles go to base endpoint
                url = self.base_url
            else:
                # Collection bundles can be posted as regular resources
                url = f"{self.base_url}/Bundle"
        else:
            # Regular resources go to their type endpoint
            url = f"{self.base_url}/{resource_type}"
        
        response = httpx.post(url, headers=self.headers, json=resource, timeout=60.0, verify=False, follow_redirects=True)
        response.raise_for_status()
        return response.json()
    
    def update_resource(
        self, 
        resource: Dict[str, Any]
    ) -> Dict[str, Any]:
        """Update an existing FHIR resource.
        
        Args:
            resource: The FHIR resource to update (must include "resourceType" and "id")
        
        Returns:
            The updated FHIR resource
        
        Raises:
            httpx.HTTPStatusError: If the request fails
        """
        resource_type = resource.get("resourceType")
        resource_id = resource.get("id")
        
        if not resource_type:
            raise ValueError("Resource must include 'resourceType' field")
        if not resource_id:
            raise ValueError("Resource must include 'id' field for updates")
        
        url = f"{self.base_url}/{resource_type}/{resource_id}"
        response = httpx.put(url, headers=self.headers, json=resource, timeout=30.0, verify=False, follow_redirects=True)
        response.raise_for_status()
        return response.json()
    
    def delete_resource(self, resource_type: str, resource_id: str) -> dict:
        """Delete a FHIR resource by type and id."""
        url = f"{self.base_url}/{resource_type}/{resource_id}"
        resp = httpx.delete(url, headers=self.headers, timeout=30.0, verify=False, follow_redirects=True)
        if resp.status_code == 204:
            return {"success": True}
        try:
            return resp.json()
        except Exception:
            return {"success": resp.status_code in (200, 202)}

    def get_capabilities(self, resource_type: str = "", summary: bool = True) -> dict:
        """Get the FHIR capability statement, or a short summary of it.

        A HAPI server's full statement is about 2 MB. Returning that document
        makes browser inspectors stall while they render it.
        """
        # Per-type /$metadata is not supported by HAPI (it returns 400).
        # Always read the server statement and narrow it locally.
        url = f"{self.base_url}/metadata"
        resp = httpx.get(url, headers=self.headers, timeout=30.0, verify=False, follow_redirects=True)
        resp.raise_for_status()
        payload = resp.json()
        if summary:
            return self._summarize_capabilities(payload, resource_type)
        if not resource_type:
            return payload
        match = self._resource_entry(payload, resource_type)
        if match is None:
            return {"resourceType": payload.get("resourceType"), "resource": None, "message": f"No {resource_type} entry in the capability statement"}
        return match

    def _resource_entry(self, payload: Dict[str, Any], resource_type: str) -> Optional[dict]:
        for rest in payload.get("rest") or []:
            for resource in rest.get("resource") or []:
                if resource.get("type") == resource_type:
                    return resource
        return None

    def _summarize_capabilities(self, payload: Dict[str, Any], resource_type: str = "") -> dict:
        """Keep the server identity and each resource's interactions."""
        resources = []
        for rest in payload.get("rest") or []:
            for resource in rest.get("resource") or []:
                if resource_type and resource.get("type") != resource_type:
                    continue
                item = {
                    "type": resource.get("type"),
                    "interaction": [
                        interaction.get("code")
                        for interaction in resource.get("interaction") or []
                        if interaction.get("code")
                    ],
                }
                if resource_type:
                    item["searchParam"] = [
                        {"name": param.get("name"), "type": param.get("type")}
                        for param in resource.get("searchParam") or []
                        if param.get("name")
                    ]
                resources.append(item)
        return {
            "resourceType": payload.get("resourceType"),
            "fhirVersion": payload.get("fhirVersion"),
            "status": payload.get("status"),
            "software": payload.get("software"),
            "implementation": payload.get("implementation"),
            "format": payload.get("format"),
            "resourceCount": len(resources),
            "resources": resources,
            "summary": True,
        }

    def verify_connection(self) -> tuple[bool, str]:
        """Verify connectivity to the FHIR server using a capability statement.
        
        Returns:
            Tuple of (success, message)
        """
        try:
            url = f"{self.base_url}/metadata"
            
            # Create a client with more lenient settings
            client = httpx.Client(
                timeout=60.0,
                verify=False,
                follow_redirects=True
            )
            
            try:
                response = client.get(url, headers=self.headers)
                response.raise_for_status()
                metadata = response.json()
                fhir_version = metadata.get("fhirVersion", "unknown")
                return True, f"FHIR server connection successful (FHIR version: {fhir_version})"
            finally:
                client.close()
                
        except httpx.TimeoutException:
            return False, f"Connection to FHIR server timed out. Check network/firewall settings or server availability."
        except httpx.ConnectError as e:
            return False, f"Failed to connect to FHIR server: {str(e)}"
        except httpx.RemoteProtocolError as e:
            return False, f"Server disconnected: {str(e)}. This may indicate network/firewall issues or the server requires specific authentication/headers."
        except httpx.RequestError as e:
            return False, f"Failed to connect to FHIR server: {str(e)}"
        except httpx.HTTPStatusError as e:
            return False, f"FHIR server returned error: {e.response.status_code} {e.response.text}"
        except Exception as e:
            return False, f"Unexpected error: {str(e)}"

