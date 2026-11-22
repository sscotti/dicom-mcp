# Quick Integration Guide: Adding UI Components to dicom-mcp

The sample files are in the repo. They are not connected to the running server. `server.py` does not call `register_ui_components_from_manifest`, `web_ui.py` has no `/ui/...` route, and no tool sets a UI resource URI. Calling `query_patients` does not open the page. Steps 2 and 4 below are the remaining work.

## What You Get

- Plain HTML, CSS, and JavaScript. No React or Vue.
- After the registration in Step 2, a client that renders MCP UI resources can show the page.
- Existing tools keep working. They do not display the page until a tool references it.

## Step 1: Files Already Created

I've created:
- ✅ `src/dicom_mcp/ui_components/patient-query.html` - Sample UI component
- ✅ `src/dicom_mcp/ui_helper.py` - Helper functions for registration
- ✅ Updated `resources/manifest.yaml` - Added UI component entry

## Step 2: Integrate into server.py

Add this import at the top of `src/dicom_mcp/server.py`:

```python
from .ui_helper import register_ui_components_from_manifest
```

Then, in the `create_dicom_mcp_server` function, after your existing resource registration code (around line 280-330), add:

```python
# Register UI components from manifest
try:
    ui_count = register_ui_components_from_manifest(
        resource_manager=resource_manager,
        config_path=config_path_obj,
        manifest_resources={res.id: res.to_dict() for res in resource_catalog.values()}
    )
    if ui_count > 0:
        logger.info(f"Registered {ui_count} UI component(s)")
except Exception as e:
    logger.warning(f"Could not register UI components: {e}")
```

## Step 3: Test in the MCP Inspector

1. Start the server with the Inspector command in the main README.

2. Before Step 2, the Resources tab may already list "Patient Query UI" as an ordinary saved resource. Opening it shows the HTML source. It is not an interactive panel, and no tool opens it.

3. After Step 2, the helper also registers `ui://dicom-mcp/patient-query-ui`. A client still opens that only when a tool references the URI. None do.

## Step 4: Enhance Your FastAPI Web UI

Your existing `web_ui.py` can serve these components! Add this route:

```python
@app.get("/ui/{component_id}")
async def serve_ui_component(component_id: str):
    """Serve MCP UI components via FastAPI."""
    from pathlib import Path
    ui_dir = Path(__file__).parent / "ui_components"
    html_file = ui_dir / f"{component_id}.html"
    
    if html_file.exists():
        return HTMLResponse(content=html_file.read_text())
    else:
        raise HTTPException(status_code=404, detail="UI component not found")
```

Then embed in your web UI:
```html
<iframe src="/ui/patient-query" style="width: 100%; height: 600px; border: none;"></iframe>
```

## Step 5: Create More UI Components

Copy the pattern from `patient-query.html` to create:
- `study-viewer.html` - Display study details
- `dicom-move.html` - DICOM transfer interface  
- `report-viewer.html` - PDF report viewer
- `fhir-search.html` - FHIR resource search

Add each to `manifest.yaml`:
```yaml
  - id: "study-viewer-ui"
    name: "Study Viewer UI"
    description: "Interactive UI for viewing DICOM studies"
    filename: "../src/dicom_mcp/ui_components/study-viewer.html"
    media_type: "application/vnd.mcp.ui"
    tags: ["ui", "dicom", "study"]
```

## How It Works

1. **HTML Files** - Your UI components are plain HTML files
2. **MCP Resources** - Registered with MIME type `application/vnd.mcp.ui`
3. **Tool Integration** - Tools can reference UI via `_meta.ui.resourceUri` (when FastMCP supports it)
4. **MCP clients** - A client that supports MCP UI can render a component after a tool references its URI. No tool does that yet.

## Next Steps

1. Apply Step 2, then open the resource in the MCP Inspector
2. Create UI components for your most-used tools
3. Enhance your FastAPI web UI to embed components
4. Consider adding MCP SDK JavaScript to components for full interactivity

## Resources

- See `MCP_UI_COMPONENTS_GUIDE.md` for detailed documentation
- Check `src/dicom_mcp/ui_helper.py` for helper functions
- Look at `patient-query.html` as a template for new components
