"""Actual final-state routing, no model nodes: python -m connectors.langgraph_demo."""
from typing import TypedDict
import json
from langgraph.graph import StateGraph, START, END
from omniagent.bridge import Bridge
from connectors.sdk_demo import POLICY,GOOD,BAD


class State(TypedDict,total=False):
    records:list[dict[str,str]]
    gate:dict
    delivered:bool


def build(policy):
    bridge=Bridge(policy)
    graph=StateGraph(State)
    graph.add_node('verify',lambda state:{'gate':bridge.dispatch('verify_report',{'records':state['records']})})
    graph.add_node('deliver',lambda state:{'delivered':True})
    graph.add_node('review',lambda state:{'delivered':False})
    graph.add_edge(START,'verify')
    graph.add_conditional_edges('verify',lambda state:'deliver' if state['gate']['allowed'] else 'review')
    graph.add_edge('deliver',END);graph.add_edge('review',END)
    return graph.compile()


def main():
    graph=build(POLICY)
    outcomes=[graph.invoke({'records':rows})['delivered'] for rows in (GOOD,BAD)]
    assert outcomes==[True,False]
    print(json.dumps({'platform':'langgraph','delivered':outcomes}))


if __name__=='__main__':main()
