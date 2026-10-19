"""Native FreeCAD document hierarchy extraction adapter."""

from __future__ import annotations

from typing import Any

ROLE_MAP: dict[str, str] = {
    "App::Part": "part",
    "PartDesign::Body": "body",
    "Sketcher::SketchObject": "sketch",
    "PartDesign::Pad": "feature",
    "PartDesign::Pocket": "feature",
    "PartDesign::Fillet": "feature",
    "PartDesign::Chamfer": "feature",
    "PartDesign::Revolution": "feature",
    "PartDesign::Groove": "feature",
    "Part::Extrusion": "feature",
    "App::DocumentObjectGroup": "group",
    "App::Origin": "datum_reference",
    "App::Plane": "datum_reference",
    "App::Line": "datum_reference",
}

MAX_DEPTH = 8
MAX_NODES = 200
MAX_EDGES = 500


def classify_role(type_id: str) -> str:
    if type_id in ROLE_MAP:
        return ROLE_MAP[type_id]
    if type_id.startswith("PartDesign::"):
        return "feature"
    if type_id.startswith("Part::"):
        return "feature"
    return "standalone_object"


def extract_hierarchy(
    document: Any,
    object_id_map: dict[int, str],
) -> dict[str, Any]:
    """Extract bounded containment hierarchy from a FreeCAD document.

    Containment is derived from Group properties of container objects
    (App::Part, PartDesign::Body, App::DocumentObjectGroup), NOT from
    dependency links. Uses existing lifecycle-safe opaque identity map.
    """
    objects = list(document.Objects)
    name_to_obj: dict[str, Any] = {}
    for obj in objects:
        name_to_obj[obj.Name] = obj

    # Build containment edges (parent -> children)
    containment: dict[str, list[str]] = {}
    has_parent: set[str] = set()
    for obj in objects:
        group_prop = getattr(obj, "Group", None)
        if group_prop is None or not isinstance(group_prop, list | tuple):
            continue
        children_names = []
        for child in group_prop:
            child_name = getattr(child, "Name", None)
            if child_name and child_name in name_to_obj:
                children_names.append(child_name)
                has_parent.add(child_name)
        if children_names:
            containment[obj.Name] = sorted(children_names)

    nodes: list[dict[str, Any]] = []
    root_ids: list[str] = []
    truncated = len(objects) > MAX_NODES

    for obj in objects[:MAX_NODES]:
        name = obj.Name
        role = classify_role(obj.TypeId)
        oid = object_id_map.get(id(obj), f"unknown_{name}")
        children = sorted(containment.get(name, []))[:50]
        node = {
            "object_id": oid,
            "internal_name": name,
            "type_id": obj.TypeId,
            "role": role,
            "children": children,
        }
        nodes.append(node)
        if name not in has_parent:
            root_ids.append(name)

    all_edges: list[dict[str, str]] = []
    for parent_name, child_names in sorted(containment.items()):
        for child_name in child_names:
            all_edges.append({"parent": parent_name, "child": child_name})

    return {
        "schema_version": "cadforge.hierarchy/0.1",
        "nodes": nodes[:MAX_NODES],
        "edges": all_edges[:MAX_EDGES],
        "root_ids": root_ids[:MAX_NODES],
        "total_objects": len(objects),
        "truncated": truncated,
    }
