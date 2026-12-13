# Functional palette / 颜色语义

| Role | Stroke and label | Panel background | Use |
| --- | --- | --- | --- |
| Agent and decisions | `#345BA5` | `#E6EDFC` | Model, execution gate or policy decision |
| RAG and knowledge | `#267650` | `#E3F3EA` | Scope, retrieval, evidence or knowledge processing |
| HITL and human review | `#95631D` | `#FFF0D8` | Human decision, checkpoint interaction and review notes |
| MCP and tools | `#7052AD` | `#EEE8FA` | Tool execution, adapters and MCP interfaces |
| Exception and stop | `#AA4444` | `#FBE6E6` | Rejection, unavailable input and failure |
| Storage and infrastructure | `#536174` | `#EDF0F4` | Databases, file storage, manifests and service boundaries |

Use `#152840` for body text, `#52637A` for secondary text and `#D7E0EB` for dividers. Color is reinforced with labels, arrows and state names. A diagram includes only the role chips used by its flow nodes. Sequence, ER and state figures keep the conventions and labels of their diagram family.

The JSON [palette tokens](components/palette.json) are the renderer’s color authority. For node classes shared with native Mermaid, the SVG presentation maps the original class and visible label to a documented role without changing node text or graph topology.
