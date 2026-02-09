#!/usr/bin/env python3

import secrets
import hmac
import hashlib
from typing import Dict, List, Tuple, Optional
import networkx as nx

DIGEST_LEN_HEX = 16
DOMAIN_NODE = "node-id:"
DOMAIN_EDGE = "edge-id:"
DOMAIN_CONCENTRATOR = "concentrator-id:"


def generate_secret_key() -> bytes:
    return secrets.token_bytes(32)


def hmac_sha3_hex(value: str, key: bytes, length_hex: int = 16, domain: str = "node-id:") -> str:
    msg = (domain + value).encode("utf-8")
    digest = hmac.new(key, msg, hashlib.sha3_256).hexdigest()
    return digest[:length_hex]


def create_graph_from_data(data: Dict) -> nx.Graph:
    G = nx.Graph()

    for node in data.get('nodes', []):
        node_id = node.get('id')
        if node_id is not None:
            G.add_node(node_id, **node)

    for edge in data.get('edges', []):
        from_id = edge.get('from')
        to_id = edge.get('to')
        if from_id is not None and to_id is not None:
            G.add_edge(from_id, to_id, **edge)

    return G


def anonymize_solution(
    data: Dict,
    concentrator_ids: List,
    key: Optional[bytes] = None,
    anonymization_method: str = "hybrid"
) -> Tuple[Dict, Dict]:
    if key is None:
        key = generate_secret_key()

    G = create_graph_from_data(data)
    concentrator_set = set(concentrator_ids)

    if anonymization_method == "simple":
        node_mapping = {}
        for node_id in G.nodes():
            anon_id = hmac_sha3_hex(str(node_id), key, DIGEST_LEN_HEX, DOMAIN_NODE)
            node_mapping[node_id] = anon_id

        anon_data = {
            "nodes": [],
            "edges": [],
            "concentrators": [],
            "metadata": {
                "anonymization_method": "simple",
                "original_node_count": len(data['nodes']),
                "original_edge_count": len(data.get('edges', [])),
                "concentrator_count": len(concentrator_ids)
            }
        }

        for node in data['nodes']:
            orig_id = node.get('id')
            if orig_id in node_mapping:
                anon_node = node.copy()
                anon_node['id'] = node_mapping[orig_id]
                anon_node.pop('label', None)
                anon_node.pop('desc_type', None)
                anon_data['nodes'].append(anon_node)

        for edge in data.get('edges', []):
            from_id = edge.get('from')
            to_id = edge.get('to')
            if from_id in node_mapping and to_id in node_mapping:
                anon_edge = edge.copy()
                anon_edge['from'] = node_mapping[from_id]
                anon_edge['to'] = node_mapping[to_id]
                anon_data['edges'].append(anon_edge)

        anon_data['concentrators'] = [
            node_mapping[cid] for cid in concentrator_ids
            if cid in node_mapping
        ]

        mapping = {
            "node_mapping": {str(k): str(v) for k, v in node_mapping.items()},
            "concentrator_mapping": {
                str(cid): str(node_mapping[cid])
                for cid in concentrator_ids
                if cid in node_mapping
            }
        }

    elif anonymization_method == "hybrid":
        node_mapping = {}
        edge_mapping = {}

        for node_id in G.nodes():
            anon_node = hmac_sha3_hex(f"node_{node_id}", key, DIGEST_LEN_HEX, "hybrid-node:")
            node_mapping[node_id] = anon_node

        for i, edge in enumerate(G.edges()):
            edge_signature = f"edge_{edge[0]}_{edge[1]}_{i}"
            anon_edge_node = hmac_sha3_hex(edge_signature, key, DIGEST_LEN_HEX, "hybrid-edge:")
            edge_mapping[edge] = anon_edge_node

        anon_data = {
            "nodes": [],
            "edges": [],
            "concentrators": [],
            "metadata": {
                "anonymization_method": "hybrid",
                "original_node_count": len(data['nodes']),
                "original_edge_count": len(data.get('edges', [])),
                "concentrator_count": len(concentrator_ids),
                "note": "Transformed structure: original edges became nodes"
            }
        }

        for node in data['nodes']:
            orig_id = node.get('id')
            if orig_id in node_mapping:
                anon_node = {
                    "id": node_mapping[orig_id],
                    "type": "original_node",
                    "original_type": node.get('type', 'unknown')
                }
                anon_data['nodes'].append(anon_node)

        for edge, anon_edge_id in edge_mapping.items():
            anon_node = {
                "id": anon_edge_id,
                "type": "transformed_edge"
            }
            anon_data['nodes'].append(anon_node)

            orig_from, orig_to = edge
            if orig_from in node_mapping and orig_to in node_mapping:
                anon_data['edges'].append({
                    "from": anon_edge_id,
                    "to": node_mapping[orig_from]
                })
                anon_data['edges'].append({
                    "from": anon_edge_id,
                    "to": node_mapping[orig_to]
                })

        anon_data['concentrators'] = [
            node_mapping[cid] for cid in concentrator_ids
            if cid in node_mapping
        ]

        mapping = {
            "node_mapping": {str(k): str(v) for k, v in node_mapping.items()},
            "edge_mapping": {f"{k[0]}_{k[1]}": str(v) for k, v in edge_mapping.items()},
            "concentrator_mapping": {
                str(cid): str(node_mapping[cid])
                for cid in concentrator_ids
                if cid in node_mapping
            }
        }

    else:  # "edges" method
        node_mapping = {}
        edge_mapping = {}

        for node_id in G.nodes():
            anon_node = hmac_sha3_hex(str(node_id), key, DIGEST_LEN_HEX, DOMAIN_NODE)
            node_mapping[node_id] = anon_node

        for i, edge in enumerate(G.edges()):
            edge_id = f"edge_{i}_{edge[0]}_{edge[1]}"
            anon_edge_node = hmac_sha3_hex(edge_id, key, DIGEST_LEN_HEX, DOMAIN_EDGE)
            edge_mapping[edge] = anon_edge_node

        anon_data = {
            "nodes": [],
            "edges": [],
            "concentrators": [],
            "metadata": {
                "anonymization_method": "edges",
                "original_node_count": len(data['nodes']),
                "original_edge_count": len(data.get('edges', [])),
                "concentrator_count": len(concentrator_ids)
            }
        }

        for node in data['nodes']:
            orig_id = node.get('id')
            if orig_id in node_mapping:
                anon_node = {
                    "id": node_mapping[orig_id],
                    "type": "original_node",
                    "original_type": node.get('type', 'unknown')
                }
                anon_data['nodes'].append(anon_node)

        for edge, anon_edge_id in edge_mapping.items():
            anon_node = {
                "id": anon_edge_id,
                "type": "transformed_edge"
            }
            anon_data['nodes'].append(anon_node)

            orig_from, orig_to = edge
            if orig_from in node_mapping and orig_to in node_mapping:
                anon_data['edges'].append({
                    "from": anon_edge_id,
                    "to": node_mapping[orig_from]
                })
                anon_data['edges'].append({
                    "from": anon_edge_id,
                    "to": node_mapping[orig_to]
                })

        anon_data['concentrators'] = [
            node_mapping[cid] for cid in concentrator_ids
            if cid in node_mapping
        ]

        mapping = {
            "node_mapping": {str(k): str(v) for k, v in node_mapping.items()},
            "edge_mapping": {f"{k[0]}_{k[1]}": str(v) for k, v in edge_mapping.items()},
            "concentrator_mapping": {
                str(cid): str(node_mapping[cid])
                for cid in concentrator_ids
                if cid in node_mapping
            }
        }

    return anon_data, mapping
