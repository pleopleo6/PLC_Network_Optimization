#!/usr/bin/env python3

from typing import Dict, List, Optional, Union


class NodeClassifier:

    def __init__(self, priority_config: Optional[Dict[str, float]] = None):
        if priority_config is None:
            self.priority_config = {
                "Immeuble": 1.0,
                "Depart poste MT/BT": 0.5,
                "Poste MT/BT": 0.5,
                "Point de fourniture BT": 0.3,
                "Manchon de protection BT": 0.1,
            }
        else:
            self.priority_config = priority_config.copy()

        self.default_priority = 0.5

    def get_priority(self, node: Dict) -> float:
        desc_type = node.get('desc_type', '')
        if desc_type in self.priority_config:
            return self.priority_config[desc_type]

        node_type = node.get('type', '')
        if node_type in self.priority_config:
            return self.priority_config[node_type]

        return self.default_priority

    def classify_nodes(self, nodes: List[Dict]) -> Dict[int, float]:
        priorities = {}
        for node in nodes:
            node_id = node.get('id')
            if node_id is not None:
                priorities[node_id] = self.get_priority(node)
        return priorities

    def classify_nodes_by_index(self, nodes: List[Dict]) -> List[float]:
        return [self.get_priority(node) for node in nodes]

    def add_priority_rule(self, key: str, priority: float):
        if not 0.0 <= priority <= 1.0:
            raise ValueError(f"Priority must be between 0 and 1, got: {priority}")
        self.priority_config[key] = priority

    def remove_priority_rule(self, key: str):
        if key in self.priority_config:
            del self.priority_config[key]

    def get_config(self) -> Dict[str, float]:
        return self.priority_config.copy()

    def set_default_priority(self, priority: float):
        if not 0.0 <= priority <= 1.0:
            raise ValueError(f"Priority must be between 0 and 1, got: {priority}")
        self.default_priority = priority

    def print_config(self):
        print("Priority configuration:")
        print(f"Default: {self.default_priority}")
        sorted_rules = sorted(self.priority_config.items(), key=lambda x: x[1], reverse=True)
        for key, priority in sorted_rules:
            print(f"  {key:30s} -> {priority:.2f}")


_default_classifier = NodeClassifier()


def get_default_classifier() -> NodeClassifier:
    return _default_classifier


def create_custom_classifier(priority_config: Dict[str, float]) -> NodeClassifier:
    return NodeClassifier(priority_config=priority_config)
