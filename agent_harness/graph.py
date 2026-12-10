from functools import partial

from langgraph.graph import END, START, StateGraph

from . import nodes
from .llm_client import get_llm
from .state import BugFixState


def route_after_verify(state: BugFixState):
    if state["status"] == "VERIFIED":
        return "review"
    if state["status"] == "STUCK" or state["attempt"] >= state["max_retries"]:
        return "escalate"
    return "patch"


def build_graph(llm=None):
    llm = get_llm() if llm is None else llm
    graph = StateGraph(BugFixState)
    graph.add_node("localize", partial(nodes.localize_node, llm=llm))
    graph.add_node("reproduce", nodes.reproduce_node)
    graph.add_node("patch", partial(nodes.patch_node, llm=llm))
    graph.add_node("verify", nodes.verify_node)
    graph.add_node("review", nodes.review_node)
    graph.add_node("escalate", nodes.escalate_node)

    graph.add_edge(START, "localize")
    graph.add_edge("localize", "reproduce")
    # Never patch a green/broken repro, or verify a rejected write.
    for source, target in [("reproduce", "patch"), ("patch", "verify")]:
        graph.add_conditional_edges(source, lambda s: "stop" if s["status"] == "BLOCKED" else "go",
                                    {"go": target, "stop": "escalate"})
    graph.add_conditional_edges("verify", route_after_verify, ["review", "escalate", "patch"])
    graph.add_edge("review", END)
    graph.add_edge("escalate", END)
    return graph.compile()
