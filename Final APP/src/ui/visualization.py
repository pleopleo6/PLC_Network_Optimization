import json
from typing import Dict, List, Optional
import numpy as np

from PySide6.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QFrame, QGridLayout,
    QPushButton, QProgressBar
)
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPainter, QColor, QPen, QBrush, QFont
from .styles import AppStyles


class GraphViewerWidget(QWidget):
    node_selection_changed = Signal(set)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.data = None
        self.original_data = None
        self.positions = {}
        self.setMinimumHeight(400)
        self.setFocusPolicy(Qt.StrongFocus)

        self.max_nodes_display = 5000
        self.max_edges_display = 10000
        self.node_size_scale = 2.0
        self.show_edges = True
        self.show_labels = True

        self.adaptive_display = True
        self.min_node_size_for_display = 2.0

        self.display_nodes = []
        self.display_edges = []

        self.viewport_margin = 100

        self.selected_nodes = set()
        self.node_radii = {}
        self.hovered_node = None
        self.setMouseTracking(True)

        self.concentrator_nodes = set()

        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.base_positions = {}
        self.is_panning = False
        self.pan_start_x = 0
        self.pan_start_y = 0
        self.pan_initial_x = 0.0
        self.pan_initial_y = 0.0

        self.is_selecting = False
        self.selection_start = None
        self.selection_end = None

        self.is_isolated = False

    def load_data(self, data: Dict):
        import copy
        self.original_data = copy.deepcopy(data)
        self.data = data
        self.selected_nodes.clear()
        self.concentrator_nodes.clear()
        self.is_isolated = False
        self._prepare_display_data()
        self._compute_layout()
        self.update()

    def update_graph(self, data: Dict):
        self.load_data(data)

    def clear_selection(self):
        self.selected_nodes.clear()
        self.update()
        self.node_selection_changed.emit(self.selected_nodes.copy())

    def set_selected_nodes(self, node_ids: set):
        self.selected_nodes = node_ids.copy()
        self.update()
        self.node_selection_changed.emit(self.selected_nodes.copy())

    def set_concentrators(self, concentrator_ids: set):
        normalized_set = set()
        for cid in concentrator_ids:
            normalized_set.add(cid)
            try:
                if isinstance(cid, str) and cid.isdigit():
                    normalized_set.add(int(cid))
                elif isinstance(cid, int):
                    normalized_set.add(str(cid))
            except:
                pass

        self.concentrator_nodes = normalized_set
        self.update()

    def _prepare_display_data(self):
        if not self.data:
            return

        nodes = self.data.get('nodes', [])
        edges = self.data.get('edges', [])
        n_nodes = len(nodes)
        n_edges = len(edges)

        if self.adaptive_display and n_nodes > 500:
            zoom_factor = max(0.5, min(2.0, self.zoom_factor))
            effective_max_nodes = int(self.max_nodes_display * zoom_factor)
            effective_max_edges = int(self.max_edges_display * zoom_factor)
        else:
            effective_max_nodes = self.max_nodes_display
            effective_max_edges = self.max_edges_display

        if n_nodes > effective_max_nodes:
            self.display_nodes = self._smart_sample_nodes(nodes, effective_max_nodes)
            node_ids = set(node['id'] for node in self.display_nodes)
            self.display_edges = [
                e for e in edges
                if e.get('from') in node_ids and e.get('to') in node_ids
            ][:effective_max_edges]
        else:
            self.display_nodes = nodes
            if n_edges > effective_max_edges:
                self.display_edges = edges[:effective_max_edges]
            else:
                self.display_edges = edges

    def _smart_sample_nodes(self, nodes: List[Dict], max_count: int) -> List[Dict]:
        if len(nodes) <= max_count:
            return nodes

        smartnodes = set(self.data.get('smartnodes', []))
        important_nodes = []
        regular_nodes = []

        for node in nodes:
            if node['id'] in smartnodes or node.get('type') in ['200', '310']:
                important_nodes.append(node)
            else:
                regular_nodes.append(node)

        result = important_nodes.copy()
        remaining_slots = max_count - len(result)

        if remaining_slots > 0:
            step = max(1, len(regular_nodes) // remaining_slots)
            result.extend(regular_nodes[::step][:remaining_slots])

        return result[:max_count]

    def _compute_layout(self):
        if not self.display_nodes:
            return

        n = len(self.display_nodes)
        if n == 0:
            return

        try:
            import networkx as nx

            G = nx.Graph()
            for node in self.display_nodes:
                G.add_node(node['id'])
            for edge in self.display_edges:
                if edge.get('from') in G and edge.get('to') in G:
                    G.add_edge(edge.get('from'), edge.get('to'))

            if n > 1000:
                k = max(2.0, 4.0 / np.sqrt(n))
                iterations = 20
            elif n > 500:
                k = max(1.5, 3.0 / np.sqrt(n))
                iterations = 30
            elif n > 100:
                k = max(1.2, 2.0 / np.sqrt(n))
                iterations = 40
            else:
                k = 1.0 / np.sqrt(n) if n > 0 else 1.0
                iterations = 50 if n < 100 else 30

            pos = nx.spring_layout(G, k=k, iterations=iterations, seed=42)

            width = max(self.width() - 80, 200)
            height = max(self.height() - 80, 200)

            self.base_positions = {}
            for node_id, (x, y) in pos.items():
                self.base_positions[node_id] = (
                    40 + (x + 1) * width / 2,
                    40 + (y + 1) * height / 2
                )

            self._apply_transformations()

        except ImportError:
            width = max(self.width() - 80, 200)
            height = max(self.height() - 80, 200)
            center_x = width / 2 + 40
            center_y = height / 2 + 40
            radius = min(width, height) * 0.35

            self.base_positions = {}
            for i, node in enumerate(self.display_nodes):
                angle = 2 * np.pi * i / n
                self.base_positions[node['id']] = (
                    center_x + radius * np.cos(angle),
                    center_y + radius * np.sin(angle)
                )

            self._apply_transformations()

    def _apply_transformations(self):
        self.positions = {}
        center_x = self.width() / 2
        center_y = self.height() / 2

        for node_id, (bx, by) in self.base_positions.items():
            x = (bx - center_x) * self.zoom_factor + center_x + self.pan_x
            y = (by - center_y) * self.zoom_factor + center_y + self.pan_y
            self.positions[node_id] = (x, y)

    def zoom_in(self, factor=1.2):
        old_zoom = self.zoom_factor
        self.zoom_factor = min(self.zoom_factor * factor, 5.0)
        self._apply_transformations()
        if self.adaptive_display and abs(old_zoom - self.zoom_factor) > 0.3:
            self._prepare_display_data()
        self.update()

    def zoom_out(self, factor=1.2):
        old_zoom = self.zoom_factor
        self.zoom_factor = max(self.zoom_factor / factor, 0.1)
        self._apply_transformations()
        if self.adaptive_display and abs(old_zoom - self.zoom_factor) > 0.3:
            self._prepare_display_data()
        self.update()

    def reset_view(self):
        self.zoom_factor = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self._apply_transformations()
        self.update()

    def paintEvent(self, event):
        if not self.data or not self.positions:
            painter = QPainter(self)
            painter.setPen(QColor("#95A5A6"))
            painter.drawText(self.rect(), Qt.AlignCenter, "No data loaded")
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing)

        from PySide6.QtGui import QLinearGradient
        gradient = QLinearGradient(0, 0, 0, self.height())
        gradient.setColorAt(0, QColor("#F8F9FA"))
        gradient.setColorAt(1, QColor("#FFFFFF"))
        painter.fillRect(self.rect(), gradient)

        smartnodes = set(self.data.get('smartnodes', []))

        viewport_left = -self.viewport_margin
        viewport_right = self.width() + self.viewport_margin
        viewport_top = -self.viewport_margin
        viewport_bottom = self.height() + self.viewport_margin

        # Edges
        if self.show_edges and self.display_edges:
            opacity = min(0.4, max(0.1, 200.0 / max(len(self.display_edges), 1)))
            painter.setPen(QPen(QColor("#BDC3C7"), 1.0, Qt.SolidLine))
            painter.setOpacity(opacity)

            edges_drawn = 0
            for edge in self.display_edges:
                from_id = edge.get('from')
                to_id = edge.get('to')

                if from_id in self.positions and to_id in self.positions:
                    x1, y1 = self.positions[from_id]
                    x2, y2 = self.positions[to_id]

                    if (x1 < viewport_left and x2 < viewport_left) or \
                       (x1 > viewport_right and x2 > viewport_right) or \
                       (y1 < viewport_top and y2 < viewport_top) or \
                       (y1 > viewport_bottom and y2 > viewport_bottom):
                        continue

                    painter.drawLine(int(x1), int(y1), int(x2), int(y2))
                    edges_drawn += 1

                    if edges_drawn > 5000:
                        break

        painter.setOpacity(1.0)

        # Nodes
        total_nodes = len(self.data.get('nodes', [])) if self.data else 0

        if total_nodes > 1000:
            size_multiplier = 0.6
            min_size = 4
        elif total_nodes > 500:
            size_multiplier = 0.75
            min_size = 5
        elif total_nodes > 100:
            size_multiplier = 0.85
            min_size = 6
        else:
            size_multiplier = 1.0
            min_size = 6

        base_size = 8 * self.node_size_scale * self.zoom_factor * size_multiplier
        base_size = max(min_size, min(base_size, 30))

        if total_nodes > 100:
            hitbox_multiplier = max(1.8, 2.5 - (self.zoom_factor * 0.3))
        else:
            hitbox_multiplier = 1.2

        self.node_radii.clear()

        nodes_drawn = 0
        for node in self.display_nodes:
            node_id = node['id']
            if node_id not in self.positions:
                continue

            x, y = self.positions[node_id]

            if x < viewport_left or x > viewport_right or \
               y < viewport_top or y > viewport_bottom:
                continue

            if self.adaptive_display:
                node_pixel_size = base_size * 2
                if node_pixel_size < self.min_node_size_for_display and node_id not in smartnodes:
                    continue

            nodes_drawn += 1
            if nodes_drawn > 3000:
                break

            is_concentrator = (node_id in self.concentrator_nodes or
                             str(node_id) in self.concentrator_nodes or
                             (isinstance(node_id, (int, str)) and
                              (int(node_id) if isinstance(node_id, str) and node_id.isdigit() else node_id) in self.concentrator_nodes))

            if is_concentrator:
                color = QColor("#27AE60")
                size = base_size * 2.0
                border_color = QColor("#229954")
                border_width = 4
            elif node_id in smartnodes:
                color = QColor("#E74C3C")
                size = base_size * 1.8
                border_color = QColor("#C0392B")
                border_width = 3
            elif node.get('type') == '200':
                color = QColor("#3498DB")
                size = base_size * 1.5
                border_color = QColor("#2980B9")
                border_width = 2
            elif node.get('type') == '310':
                color = QColor("#1ABC9C")
                size = base_size * 1.2
                border_color = QColor("#16A085")
                border_width = 2
            else:
                color = QColor("#95A5A6")
                size = base_size * 1.0
                border_color = QColor("#7F8C8D")
                border_width = 1

            if node_id == self.hovered_node:
                size *= 1.5
                border_width += 2
                glow_color = QColor(color)
                glow_color.setAlpha(100)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(glow_color))
                painter.drawEllipse(int(x - size * 1.5), int(y - size * 1.5),
                                  int(size * 3), int(size * 3))

            hitbox_size = size * hitbox_multiplier
            self.node_radii[node_id] = (x, y, size, hitbox_size)

            is_concentrator = (node_id in self.concentrator_nodes or
                             str(node_id) in self.concentrator_nodes or
                             (isinstance(node_id, (int, str)) and
                              (int(node_id) if isinstance(node_id, str) and node_id.isdigit() else node_id) in self.concentrator_nodes))

            if is_concentrator:
                glow_color = QColor(39, 174, 96, 80)
                painter.setPen(Qt.NoPen)
                painter.setBrush(QBrush(glow_color))
                glow_radius = size + 8
                painter.drawEllipse(int(x - glow_radius), int(y - glow_radius),
                                  glow_radius * 2, glow_radius * 2)

            if node_id in self.selected_nodes:
                selection_color = QColor(243, 156, 18)
                painter.setPen(QPen(selection_color, 5))
                selection_color.setAlpha(40)
                painter.setBrush(QBrush(selection_color))
                selection_radius = size + 12
                painter.drawEllipse(int(x - selection_radius), int(y - selection_radius),
                                  selection_radius * 2, selection_radius * 2)

            if len(self.display_nodes) < 200:
                painter.setPen(Qt.NoPen)
                shadow_color = QColor(0, 0, 0, 40)
                painter.setBrush(QBrush(shadow_color))
                painter.drawEllipse(int(x - size + 2), int(y - size + 2), size * 2, size * 2)

            painter.setBrush(QBrush(color))
            painter.setPen(QPen(border_color, border_width))
            painter.drawEllipse(int(x - size), int(y - size), size * 2, size * 2)

            if node_id in smartnodes:
                painter.setBrush(QBrush(QColor(255, 255, 255)))
                painter.setPen(Qt.NoPen)
                indicator_size = max(3, size * 0.4)
                painter.drawEllipse(int(x - indicator_size/2), int(y - indicator_size/2),
                                  int(indicator_size), int(indicator_size))

            should_show_label = (
                self.show_labels and
                (node_id in smartnodes or
                 node.get('type') == '200' or
                 self.zoom_factor > 1.2 or
                 len(self.display_nodes) < 150)
            )

            if should_show_label:
                painter.setPen(QColor("#2C3E50"))
                font = QFont()
                font_size = max(9, int(10 * min(self.zoom_factor, 2.0)))
                font.setPointSize(font_size)
                font.setBold(node_id in smartnodes)
                painter.setFont(font)

                if node_id in smartnodes:
                    label = f"ID:{node_id} (SM)"
                else:
                    label = f"ID:{node_id}"
                label = label[:20]

                metrics = painter.fontMetrics()
                text_width = metrics.horizontalAdvance(label)
                text_height = metrics.height()
                padding = 4

                rect_x = int(x + size + 5)
                rect_y = int(y - text_height/2 - padding/2)
                rect_w = text_width + padding * 2
                rect_h = text_height + padding

                label_bg = QColor(255, 255, 255, 240)
                painter.setBrush(QBrush(label_bg))
                painter.setPen(QPen(QColor("#BDC3C7"), 1))
                painter.drawRoundedRect(rect_x, rect_y, rect_w, rect_h, 3, 3)

                painter.setPen(QColor("#2C3E50"))
                painter.drawText(rect_x + padding, rect_y + text_height - 2, label)

        # Selection rectangle
        if self.is_selecting and self.selection_start and self.selection_end:
            selection_rect_color = QColor(52, 152, 219)
            painter.setPen(QPen(selection_rect_color, 2, Qt.DashLine))
            selection_rect_color.setAlpha(30)
            painter.setBrush(QBrush(selection_rect_color))
            x1, y1 = self.selection_start
            x2, y2 = self.selection_end
            painter.drawRect(int(min(x1, x2)), int(min(y1, y2)),
                           int(abs(x2 - x1)), int(abs(y2 - y1)))

        self._draw_legend(painter)
        self._draw_info(painter)
        self._draw_controls(painter)

    def _draw_legend(self, painter):
        painter.setPen(QColor("#2C3E50"))

        legend_items = [
            ("#E74C3C", "Smart Nodes"),
            ("#3498DB", "MT/BT Stations"),
            ("#1ABC9C", "BT Supply"),
            ("#95A5A6", "Other")
        ]

        x_start = 10
        y_start = self.height() - 80

        for i, (color, label) in enumerate(legend_items):
            x = x_start + i * 120

            painter.setBrush(QBrush(QColor(color)))
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(x, y_start, 8, 8)

            painter.setPen(QColor("#2C3E50"))
            font = QFont()
            font.setPointSize(8)
            painter.setFont(font)
            painter.drawText(x + 12, y_start + 8, label)

    def _draw_info(self, painter):
        if not self.data:
            return

        total_nodes = len(self.data.get('nodes', []))
        display_nodes = len(self.display_nodes)

        if display_nodes < total_nodes:
            info_text = f"Showing {display_nodes}/{total_nodes} nodes"

            painter.setPen(QColor("#7F8C8D"))
            font = QFont()
            font.setPointSize(9)
            font.setItalic(True)
            painter.setFont(font)
            painter.drawText(10, 20, info_text)

    def _draw_controls(self, painter):
        total_nodes = len(self.data.get('nodes', [])) if self.data else 0
        display_count = len(self.display_nodes)
        info = f"Zoom: {self.zoom_factor:.1f}x"
        if total_nodes > display_count:
            info += f" | Showing {display_count}/{total_nodes} nodes"
        info += " | Shortcuts: +/- (zoom), 0 (reset), Esc (clear), Shift+drag (select)"

        painter.setPen(QColor("#7F8C8D"))
        font = QFont()
        font.setPointSize(8)
        font.setItalic(True)
        painter.setFont(font)
        painter.drawText(10, self.height() - 10, info)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.data:
            if self.base_positions:
                self._apply_transformations()
            else:
                self._compute_layout()
            self.update()

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            x, y = event.position().x(), event.position().y()

            clicked_node = None
            smartnodes = set(self.data.get('smartnodes', [])) if self.data else set()

            candidates = []
            for node_id, node_data in self.node_radii.items():
                if len(node_data) == 4:
                    nx, ny, visual_size, hitbox_size = node_data
                else:
                    nx, ny, visual_size = node_data
                    hitbox_size = visual_size * 1.5

                dist = ((x - nx) ** 2 + (y - ny) ** 2) ** 0.5
                if dist <= hitbox_size:
                    is_important = node_id in smartnodes
                    candidates.append((node_id, dist, is_important))

            candidates.sort(key=lambda c: (not c[2], c[1]))

            if candidates:
                clicked_node = candidates[0][0]

            if clicked_node:
                modifiers = event.modifiers()
                if modifiers & Qt.ControlModifier:
                    if clicked_node in self.selected_nodes:
                        self.selected_nodes.remove(clicked_node)
                    else:
                        self.selected_nodes.add(clicked_node)
                else:
                    if clicked_node in self.selected_nodes:
                        if len(self.selected_nodes) == 1:
                            self.selected_nodes.clear()
                        else:
                            self.selected_nodes.remove(clicked_node)
                    else:
                        self.selected_nodes.add(clicked_node)

                self.update()
                self.node_selection_changed.emit(self.selected_nodes.copy())
            else:
                if event.modifiers() & Qt.ShiftModifier:
                    self.is_selecting = True
                    self.selection_start = (x, y)
                    self.selection_end = (x, y)
                else:
                    self.is_panning = True
                    self.pan_start_x = x
                    self.pan_start_y = y
                    self.pan_initial_x = self.pan_x
                    self.pan_initial_y = self.pan_y

        elif event.button() == Qt.RightButton:
            self.is_panning = True
            x, y = event.position().x(), event.position().y()
            self.pan_start_x = x
            self.pan_start_y = y
            self.pan_initial_x = self.pan_x
            self.pan_initial_y = self.pan_y

        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        x, y = event.position().x(), event.position().y()

        if self.is_panning:
            dx = x - self.pan_start_x
            dy = y - self.pan_start_y
            self.pan_x = self.pan_initial_x + dx
            self.pan_y = self.pan_initial_y + dy
            self._apply_transformations()
            self.update()
        elif self.is_selecting:
            self.selection_end = (x, y)
            self._select_nodes_in_rectangle()
            self.update()
        else:
            hovered = None
            smartnodes = set(self.data.get('smartnodes', [])) if self.data else set()
            candidates = []

            for node_id, node_data in self.node_radii.items():
                if len(node_data) == 4:
                    nx, ny, visual_size, hitbox_size = node_data
                else:
                    nx, ny, visual_size = node_data
                    hitbox_size = visual_size * 1.3

                dist = ((x - nx) ** 2 + (y - ny) ** 2) ** 0.5
                if dist <= hitbox_size:
                    is_important = node_id in smartnodes
                    candidates.append((node_id, dist, is_important))

            candidates.sort(key=lambda c: (not c[2], c[1]))

            if candidates:
                hovered = candidates[0][0]

            if hovered != self.hovered_node:
                self.hovered_node = hovered
                self.update()
                if hovered:
                    self.setCursor(Qt.PointingHandCursor)
                else:
                    self.setCursor(Qt.ArrowCursor)

        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self.is_panning:
            self.is_panning = False
        if self.is_selecting:
            self.is_selecting = False
            self.selection_start = None
            self.selection_end = None
            self.update()

        super().mouseReleaseEvent(event)

    def wheelEvent(self, event):
        delta = event.angleDelta().y()
        if delta > 0:
            self.zoom_in(1.15)
        else:
            self.zoom_out(1.15)
        super().wheelEvent(event)

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Plus or event.key() == Qt.Key_Equal:
            self.zoom_in()
        elif event.key() == Qt.Key_Minus:
            self.zoom_out()
        elif event.key() == Qt.Key_0 or event.key() == Qt.Key_Home:
            self.reset_view()
        elif event.key() == Qt.Key_Escape:
            self.clear_selection()
        super().keyPressEvent(event)

    def _select_nodes_in_rectangle(self):
        if not self.selection_start or not self.selection_end:
            return

        x1, y1 = self.selection_start
        x2, y2 = self.selection_end

        left = min(x1, x2)
        right = max(x1, x2)
        top = min(y1, y2)
        bottom = max(y1, y2)

        selected = set()
        for node_id, node_data in self.node_radii.items():
            if len(node_data) == 4:
                nx, ny, visual_size, hitbox_size = node_data
            else:
                nx, ny, visual_size = node_data

            if (left <= nx <= right and top <= ny <= bottom):
                selected.add(node_id)

        self.selected_nodes = selected
        self.node_selection_changed.emit(self.selected_nodes.copy())

    def isolate_selected_zone(self, selected_nodes: set):
        if not selected_nodes or not self.original_data:
            return False

        selected_set = selected_nodes

        filtered_nodes = [
            node for node in self.original_data.get('nodes', [])
            if node['id'] in selected_set
        ]

        filtered_edges = [
            edge for edge in self.original_data.get('edges', [])
            if edge.get('from') in selected_set and edge.get('to') in selected_set
        ]

        filtered_smartnodes = [
            sn for sn in self.original_data.get('smartnodes', [])
            if sn in selected_set
        ]

        isolated_data = {
            'nodes': filtered_nodes,
            'edges': filtered_edges,
            'smartnodes': filtered_smartnodes,
        }

        if 'config' in self.original_data:
            isolated_data['config'] = self.original_data['config']

        if 'attenuations' in self.original_data:
            filtered_attenuations = {}
            for source, att_list in self.original_data['attenuations'].items():
                if int(source) in selected_set:
                    filtered_att_list = [
                        att for att in att_list
                        if att[0] in selected_set
                    ]
                    if filtered_att_list:
                        filtered_attenuations[source] = filtered_att_list
            if filtered_attenuations:
                isolated_data['attenuations'] = filtered_attenuations

        self.data = isolated_data
        self.selected_nodes.clear()
        self.is_isolated = True
        self._prepare_display_data()
        self._compute_layout()
        self.update()
        self.node_selection_changed.emit(self.selected_nodes.copy())

        return True

    def restore_full_graph(self):
        if not self.original_data:
            return False

        import copy
        self.data = copy.deepcopy(self.original_data)
        self.selected_nodes.clear()
        self.is_isolated = False
        self._prepare_display_data()
        self._compute_layout()
        self.update()
        self.node_selection_changed.emit(self.selected_nodes.copy())

        return True


class GraphStatsWidget(QWidget):
    isolate_requested = Signal(set)
    restore_requested = Signal()
    calculate_attenuations_requested = Signal()
    solve_mds_requested = Signal()
    view_results_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.graph_widget = None
        self.selected_nodes = set()
        self.is_isolated = False
        self.init_ui()
        self.show_empty_message()

    def set_graph_widget(self, graph_widget):
        self.graph_widget = graph_widget

    def init_ui(self):
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(10)

        self.stats_frame = QFrame()
        self.stats_frame.setMaximumWidth(500)
        self.stats_frame.setStyleSheet("""
            QFrame {
                background-color: white; border-radius: 8px;
                border: 1px solid #E8ECED; padding: 0px;
            }
        """)

        self.stats_layout = QHBoxLayout(self.stats_frame)
        self.stats_layout.setContentsMargins(12, 10, 12, 10)
        self.stats_layout.setSpacing(15)

        layout.addWidget(self.stats_frame, 1)

        self.controls_frame = QFrame()
        self.controls_frame.setStyleSheet("""
            QFrame {
                background-color: white; border-radius: 8px;
                border: 1px solid #E8ECED; padding: 0px;
            }
        """)

        controls_layout = QVBoxLayout(self.controls_frame)
        controls_layout.setContentsMargins(10, 10, 10, 10)
        controls_layout.setSpacing(8)

        selection_label = QLabel("Selection")
        selection_label.setStyleSheet("""
            QLabel {
                font-size: 11px; font-weight: 600;
                color: #7F8C8D; background: transparent;
            }
        """)
        controls_layout.addWidget(selection_label)

        self.selection_count_label = QLabel("0 nodes")
        self.selection_count_label.setStyleSheet("""
            QLabel {
                font-size: 10px; color: #95A5A6; background: transparent;
            }
        """)
        controls_layout.addWidget(self.selection_count_label)

        self.isolate_button = QPushButton("Isolate Zone")
        self.isolate_button.setToolTip("Isolate the selected zone and hide the rest of the graph")
        self.isolate_button.setStyleSheet("""
            QPushButton {
                background-color: #3498DB; color: white; border: none;
                padding: 8px 12px; border-radius: 4px;
                font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #2980B9; }
            QPushButton:disabled { background-color: #BDC3C7; color: #7F8C8D; }
        """)
        self.isolate_button.setEnabled(False)
        self.isolate_button.clicked.connect(self.on_isolate_clicked)
        controls_layout.addWidget(self.isolate_button)

        self.restore_button = QPushButton("Restore")
        self.restore_button.setToolTip("Restore the full graph and show all nodes")
        self.restore_button.setStyleSheet("""
            QPushButton {
                background-color: #95A5A6; color: white; border: none;
                padding: 8px 12px; border-radius: 4px;
                font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #7F8C8D; }
            QPushButton:disabled { background-color: #BDC3C7; color: #7F8C8D; }
        """)
        self.restore_button.setEnabled(False)
        self.restore_button.clicked.connect(self.on_restore_clicked)
        controls_layout.addWidget(self.restore_button)

        controls_layout.addStretch()
        layout.addWidget(self.controls_frame)

        # Analysis
        self.analysis_frame = QFrame()
        self.analysis_frame.setMinimumWidth(280)
        self.analysis_frame.setMaximumWidth(350)
        self.analysis_frame.setStyleSheet("""
            QFrame {
                background-color: white; border-radius: 8px;
                border: 1px solid #E8ECED; padding: 0px;
            }
        """)

        analysis_layout = QVBoxLayout(self.analysis_frame)
        analysis_layout.setContentsMargins(12, 12, 12, 12)
        analysis_layout.setSpacing(8)

        analysis_label = QLabel("Analysis")
        analysis_label.setStyleSheet("""
            QLabel {
                font-size: 11px; font-weight: 600;
                color: #2C3E50; background: transparent; margin-bottom: 5px;
            }
        """)
        analysis_layout.addWidget(analysis_label)

        self.config_analysis_button = QPushButton("Configure Parameters")
        self.config_analysis_button.setToolTip("Configure attenuation calculation parameters (optional)")
        self.config_analysis_button.setStyleSheet("""
            QPushButton {
                background-color: #95A5A6; color: white; border: none;
                padding: 8px 12px; border-radius: 4px;
                font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #7F8C8D; }
        """)
        analysis_layout.addWidget(self.config_analysis_button)

        self.calc_atten_button = QPushButton("Calculate Attenuations")
        self.calc_atten_button.setToolTip("Calculate signal attenuations between all nodes in the graph")
        self.calc_atten_button.setStyleSheet("""
            QPushButton {
                background-color: #3498DB; color: white; border: none;
                padding: 8px 12px; border-radius: 4px;
                font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #2980B9; }
            QPushButton:disabled { background-color: #BDC3C7; color: #7F8C8D; }
        """)
        self.calc_atten_button.setEnabled(False)
        self.calc_atten_button.clicked.connect(lambda: self.calculate_attenuations_requested.emit())
        analysis_layout.addWidget(self.calc_atten_button)

        self.view_results_button = QPushButton("View Results")
        self.view_results_button.setToolTip("View detailed attenuation results for each node pair")
        self.view_results_button.setStyleSheet("""
            QPushButton {
                background-color: #9B59B6; color: white; border: none;
                padding: 8px 12px; border-radius: 4px;
                font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #8E44AD; }
            QPushButton:disabled { background-color: #BDC3C7; color: #7F8C8D; }
        """)
        self.view_results_button.setEnabled(False)
        self.view_results_button.clicked.connect(lambda: self.view_results_requested.emit())
        analysis_layout.addWidget(self.view_results_button)

        self.solve_mds_button = QPushButton("Solve MDS")
        self.solve_mds_button.setToolTip("Solve Minimum Dominating Set to find optimal concentrator placement")
        self.solve_mds_button.setStyleSheet("""
            QPushButton {
                background-color: #27AE60; color: white; border: none;
                padding: 8px 12px; border-radius: 4px;
                font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #229954; }
            QPushButton:disabled { background-color: #BDC3C7; color: #7F8C8D; }
        """)
        self.solve_mds_button.setEnabled(False)
        self.solve_mds_button.clicked.connect(lambda: self.solve_mds_requested.emit())
        analysis_layout.addWidget(self.solve_mds_button)

        self.progress_bar = QProgressBar()
        self.progress_bar.setStyleSheet("""
            QProgressBar {
                border: 2px solid #E8ECED; border-radius: 4px;
                background-color: white; text-align: center;
                color: #2C3E50; font-weight: 500; height: 18px; font-size: 9px;
            }
            QProgressBar::chunk {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #3498DB, stop:1 #2ECC71
                );
                border-radius: 2px;
            }
        """)
        self.progress_bar.setVisible(False)
        analysis_layout.addWidget(self.progress_bar)

        self.status_label = QLabel("")
        self.status_label.setStyleSheet("""
            QLabel {
                font-size: 9px; color: #7F8C8D; background: transparent;
            }
        """)
        self.status_label.setWordWrap(True)
        analysis_layout.addWidget(self.status_label)

        analysis_layout.addStretch()
        layout.addWidget(self.analysis_frame)

    def on_isolate_clicked(self):
        if self.graph_widget and self.selected_nodes:
            success = self.graph_widget.isolate_selected_zone(self.selected_nodes)
            if success:
                self.is_isolated = True
                self.restore_button.setEnabled(True)
                self.isolate_button.setEnabled(False)
                self.selection_count_label.setText("Zone isolated")
                if self.graph_widget.data:
                    self.update_stats(self.graph_widget.data)

    def on_restore_clicked(self):
        if self.graph_widget:
            success = self.graph_widget.restore_full_graph()
            if success:
                self.is_isolated = False
                self.restore_button.setEnabled(False)
                count = len(self.selected_nodes)
                self.selection_count_label.setText(f"{count} node{'s' if count != 1 else ''}")
                if self.graph_widget.data:
                    self.update_stats(self.graph_widget.data)

    def update_selection(self, selected_nodes: set):
        self.selected_nodes = selected_nodes
        count = len(selected_nodes)

        if self.is_isolated:
            self.selection_count_label.setText("Zone isolated")
            self.isolate_button.setEnabled(False)
        else:
            self.selection_count_label.setText(f"{count} node{'s' if count != 1 else ''}")
            self.isolate_button.setEnabled(count > 0)

    def show_empty_message(self):
        while self.stats_layout.count():
            item = self.stats_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        empty_label = QLabel("No graph loaded")
        empty_label.setStyleSheet("""
            QLabel {
                background: transparent; color: #95A5A6;
                font-size: 13px; font-style: italic;
            }
        """)
        self.stats_layout.addWidget(empty_label)
        self.stats_layout.addStretch()

    def update_stats(self, data: Dict):
        while self.stats_layout.count():
            item = self.stats_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        if not data:
            self.show_empty_message()
            return

        stats = self._calculate_stats(data)

        for key, (label, value, color) in stats.items():
            stat_container = QWidget()
            stat_container.setStyleSheet("QWidget { background: transparent; }")
            stat_layout = QVBoxLayout(stat_container)
            stat_layout.setContentsMargins(0, 0, 0, 0)
            stat_layout.setSpacing(2)

            lbl = QLabel(label)
            lbl.setStyleSheet("QLabel { background: transparent; font-weight: 600; color: #7F8C8D; font-size: 10px; }")

            val = QLabel(str(value))
            val.setStyleSheet(f"QLabel {{ background: transparent; font-size: 18px; color: {color}; font-weight: 700; }}")

            stat_layout.addWidget(lbl)
            stat_layout.addWidget(val)
            stat_layout.addStretch()

            self.stats_layout.addWidget(stat_container)

        self.stats_layout.addStretch()
        self.update()
        self.stats_frame.update()

    def _calculate_stats(self, data: Dict) -> Dict:
        stats = {}

        num_nodes = len(data.get('nodes', []))
        stats['nodes'] = ('Nodes', num_nodes, '#3498DB')

        num_edges = len(data.get('edges', []))
        stats['edges'] = ('Edges', num_edges, '#2ECC71')

        num_smart = len(data.get('smartnodes', []))
        stats['smart'] = ('Smart Nodes', num_smart, '#E74C3C')

        total_length = sum(edge.get('length', 0) for edge in data.get('edges', []))
        stats['length'] = ('Total Length (m)', f"{total_length:.0f}", '#9B59B6')

        node_types = {}
        for node in data.get('nodes', []):
            node_type = node.get('type', 'unknown')
            node_types[node_type] = node_types.get(node_type, 0) + 1

        stats['type_200'] = ('MT/BT Stations', node_types.get('200', 0), '#E67E22')
        stats['type_310'] = ('BT Supply', node_types.get('310', 0), '#1ABC9C')

        return stats
