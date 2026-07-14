from __future__ import annotations

import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app_vnext.workflow import LangGraphFeasibilityWorkflow


def main() -> int:
    workflow = LangGraphFeasibilityWorkflow()
    graph = workflow.graph.get_graph()
    print("nodes:")
    for node in graph.nodes:
        print(f"- {node}")
    print("\nmermaid:")
    try:
        print(graph.draw_mermaid())
    except Exception as exc:
        print(f"(draw_mermaid unavailable: {exc})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
