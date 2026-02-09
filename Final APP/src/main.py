#!/usr/bin/env python3

import sys
import json
from pathlib import Path
from datetime import datetime

from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QPushButton, QLabel, QFileDialog, QGroupBox, QMessageBox, QSplitter,
    QFrame, QSizePolicy, QDoubleSpinBox, QCheckBox, QComboBox, QProgressBar,
    QScrollArea, QLineEdit, QTextEdit, QDialog, QDialogButtonBox, QGridLayout,
    QTableWidget, QTableWidgetItem, QHeaderView
)
import csv
from PySide6.QtCore import Qt, Signal, QThread, QObject
from PySide6.QtGui import QFont, QCursor, QColor

from src.ui import AppStyles
from src.ui.visualization import GraphViewerWidget, GraphStatsWidget


class ClickableLabel(QLabel):
    clicked = Signal()

    def __init__(self, text="", parent=None):
        super().__init__(text, parent)
        self.setCursor(QCursor(Qt.PointingHandCursor))

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self.clicked.emit()
        super().mousePressEvent(event)


class GraphViewerApp(QMainWindow):

    def __init__(self):
        super().__init__()
        self.setWindowTitle("OptiCon - Optimization of Concentrator Placement")
        self.setMinimumSize(1400, 900)

        self.setStyleSheet(AppStyles.get_main_style())

        self.json_path = None
        self.csv_path = None
        self.graph_data = None
        self.attenuation_config = None

        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)

        layout = QVBoxLayout(self.central_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        self.create_header(layout)
        self.create_main_interface(layout)
        self.center_window()

    def create_header(self, layout):
        header = QWidget()
        header.setStyleSheet("""
            QWidget {
                background: qlineargradient(
                    x1:0, y1:0, x2:1, y2:0,
                    stop:0 #2C3E50, stop:1 #3498DB
                );
                padding: 10px 20px;
            }
        """)

        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(15, 8, 15, 8)

        title = QLabel("OptiCon")
        title.setStyleSheet("""
            QLabel {
                color: white;
                font-size: 20px;
                font-weight: 700;
                background: transparent;
                letter-spacing: 0.5px;
            }
        """)

        header_layout.addWidget(title)
        header_layout.addStretch()
        layout.addWidget(header)

    def create_main_interface(self, layout):
        self.stats_widget = GraphStatsWidget()
        self.stats_widget.setMaximumHeight(120)
        self.stats_widget.setMinimumHeight(100)
        self.stats_widget.setSizePolicy(
            QSizePolicy.Expanding,
            QSizePolicy.Fixed
        )
        layout.addWidget(self.stats_widget)

        main_splitter = QSplitter(Qt.Horizontal)

        sidebar = self.create_sidebar()
        sidebar.setMaximumWidth(320)
        sidebar.setMinimumWidth(280)

        self.graph_widget = GraphViewerWidget()
        self.graph_widget.setMinimumHeight(600)

        main_splitter.addWidget(sidebar)
        main_splitter.addWidget(self.graph_widget)
        main_splitter.setStretchFactor(0, 0)
        main_splitter.setStretchFactor(1, 1)

        layout.addWidget(main_splitter, 1)

    def create_sidebar(self):
        scroll_area = QScrollArea()
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll_area.setStyleSheet("""
            QScrollArea {
                background-color: white;
                border: none;
            }
            QScrollBar:vertical {
                background-color: #F5F6FA;
                width: 8px;
                border-radius: 4px;
            }
            QScrollBar::handle:vertical {
                background-color: #BDC3C7;
                border-radius: 4px;
                min-height: 20px;
            }
            QScrollBar::handle:vertical:hover {
                background-color: #95A5A6;
            }
        """)

        sidebar_frame = QWidget()
        sidebar_frame.setStyleSheet("QWidget { background-color: white; }")

        sidebar_layout = QVBoxLayout(sidebar_frame)
        sidebar_layout.setContentsMargins(15, 15, 15, 15)
        sidebar_layout.setSpacing(15)

        title = QLabel("Files")
        title.setStyleSheet("""
            QLabel {
                font-size: 16px;
                font-weight: 700;
                color: #2C3E50;
                background: transparent;
                padding-bottom: 10px;
                border-bottom: 2px solid #E8ECED;
            }
        """)
        sidebar_layout.addWidget(title)

        # JSON
        json_group = QVBoxLayout()
        json_label = QLabel("Graph (JSON)")
        json_label.setStyleSheet("""
            QLabel {
                font-size: 12px; font-weight: 600;
                color: #7F8C8D; background: transparent;
            }
        """)

        json_file_label = ClickableLabel("Click to select a JSON file")
        json_file_label.setStyleSheet("""
            QLabel {
                font-size: 11px; color: #95A5A6; background: transparent;
                padding: 10px; border: 2px dashed #BDC3C7;
                border-radius: 4px; min-height: 40px;
            }
            QLabel:hover {
                border-color: #3498DB; background-color: #F0F8FF; color: #3498DB;
            }
        """)
        json_file_label.setWordWrap(True)
        json_file_label.setToolTip("Click to select a JSON file")
        json_file_label.clicked.connect(self.browse_json)
        self.json_input = json_file_label

        json_group.addWidget(json_label)
        json_group.addWidget(json_file_label)
        sidebar_layout.addLayout(json_group)

        separator = QFrame()
        separator.setFrameShape(QFrame.HLine)
        separator.setStyleSheet("QFrame { color: #E8ECED; }")
        sidebar_layout.addWidget(separator)

        # CSV
        csv_group = QVBoxLayout()
        csv_label = QLabel("CSV (optional)")
        csv_label.setStyleSheet("""
            QLabel {
                font-size: 12px; font-weight: 600;
                color: #7F8C8D; background: transparent;
            }
        """)

        csv_file_label = ClickableLabel("Click to select a CSV file")
        csv_file_label.setStyleSheet("""
            QLabel {
                font-size: 11px; color: #95A5A6; background: transparent;
                padding: 10px; border: 2px dashed #BDC3C7;
                border-radius: 4px; min-height: 40px;
            }
            QLabel:hover {
                border-color: #95A5A6; background-color: #F8F9FA; color: #7F8C8D;
            }
        """)
        csv_file_label.setWordWrap(True)
        csv_file_label.setToolTip("Click to select a CSV file (optional)")
        csv_file_label.clicked.connect(self.browse_csv)
        self.csv_input = csv_file_label

        csv_group.addWidget(csv_label)
        csv_group.addWidget(csv_file_label)
        sidebar_layout.addLayout(csv_group)

        separator2 = QFrame()
        separator2.setFrameShape(QFrame.HLine)
        separator2.setStyleSheet("QFrame { color: #E8ECED; }")
        sidebar_layout.addWidget(separator2)

        # MDS Parameters
        mds_title = QLabel("MDS Parameters")
        mds_title.setStyleSheet("""
            QLabel {
                font-size: 14px; font-weight: 700; color: #2C3E50;
                background: transparent; padding-top: 10px; padding-bottom: 10px;
            }
        """)
        sidebar_layout.addWidget(mds_title)

        atten_group = QVBoxLayout()
        atten_label = QLabel("Max Attenuation (dB)")
        atten_label.setStyleSheet("""
            QLabel {
                font-size: 11px; font-weight: 600;
                color: #7F8C8D; background: transparent;
            }
        """)
        self.max_attenuation_spin = QDoubleSpinBox()
        self.max_attenuation_spin.setRange(10.0, 100.0)
        self.max_attenuation_spin.setValue(30.0)
        self.max_attenuation_spin.setSingleStep(1.0)
        self.max_attenuation_spin.setStyleSheet(AppStyles.get_input_style())
        atten_group.addWidget(atten_label)
        atten_group.addWidget(self.max_attenuation_spin)
        sidebar_layout.addLayout(atten_group)

        self.use_priority_check = QCheckBox("Use Priority Constraints")
        self.use_priority_check.setChecked(True)
        self.use_priority_check.setStyleSheet("""
            QCheckBox {
                font-size: 11px; color: #2C3E50; background: transparent;
            }
        """)
        sidebar_layout.addWidget(self.use_priority_check)

        solver_group = QVBoxLayout()
        solver_label = QLabel("Solver")
        solver_label.setStyleSheet("""
            QLabel {
                font-size: 11px; font-weight: 600;
                color: #7F8C8D; background: transparent;
            }
        """)
        self.solver_combo = QComboBox()
        self.solver_combo.addItems(["CBC", "GLPK"])
        self.solver_combo.setStyleSheet(AppStyles.get_combo_box_style())
        solver_group.addWidget(solver_label)
        solver_group.addWidget(self.solver_combo)
        sidebar_layout.addLayout(solver_group)

        separator3 = QFrame()
        separator3.setFrameShape(QFrame.HLine)
        separator3.setStyleSheet("QFrame { color: #E8ECED; }")
        sidebar_layout.addWidget(separator3)

        # Priority Parameters
        priority_title = QLabel("Priority Parameters")
        priority_title.setStyleSheet("""
            QLabel {
                font-size: 14px; font-weight: 700; color: #2C3E50;
                background: transparent; padding-top: 10px; padding-bottom: 10px;
            }
        """)
        sidebar_layout.addWidget(priority_title)

        priority_weight_group = QVBoxLayout()
        priority_weight_label = QLabel("Priority Weight")
        priority_weight_label.setStyleSheet("""
            QLabel {
                font-size: 11px; font-weight: 600;
                color: #7F8C8D; background: transparent;
            }
        """)
        self.priority_weight_spin = QDoubleSpinBox()
        self.priority_weight_spin.setRange(0.0, 10.0)
        self.priority_weight_spin.setValue(1.0)
        self.priority_weight_spin.setSingleStep(0.1)
        self.priority_weight_spin.setDecimals(1)
        self.priority_weight_spin.setStyleSheet(AppStyles.get_input_style())
        self.priority_weight_spin.setToolTip("Weight for priority importance in the objective function (1.0 = balanced)")
        priority_weight_group.addWidget(priority_weight_label)
        priority_weight_group.addWidget(self.priority_weight_spin)
        sidebar_layout.addLayout(priority_weight_group)

        custom_priority_label = QLabel("Custom Priorities by Type")
        custom_priority_label.setStyleSheet("""
            QLabel {
                font-size: 11px; font-weight: 600;
                color: #7F8C8D; background: transparent; padding-top: 5px;
            }
        """)
        sidebar_layout.addWidget(custom_priority_label)

        self.priority_spinboxes = {}

        node_type_priorities = [
            ("Immeuble", 1.0),
            ("Poste MT/BT", 0.5),
            ("Depart poste MT/BT", 0.5),
            ("Point de fourniture BT", 0.3),
            ("Manchon de protection BT", 0.1),
        ]

        for node_type, default_priority in node_type_priorities:
            type_group = QHBoxLayout()
            type_label = QLabel(f"{node_type}:")
            type_label.setStyleSheet("""
                QLabel {
                    font-size: 10px; color: #2C3E50; background: transparent;
                }
            """)
            type_label.setMinimumWidth(180)

            priority_spin = QDoubleSpinBox()
            priority_spin.setRange(0.0, 1.0)
            priority_spin.setValue(default_priority)
            priority_spin.setSingleStep(0.1)
            priority_spin.setDecimals(1)
            priority_spin.setStyleSheet("""
                QDoubleSpinBox {
                    background-color: white; border: 1px solid #E8ECED;
                    border-radius: 4px; padding: 4px 8px;
                    font-size: 10px; min-width: 60px;
                }
                QDoubleSpinBox:focus { border-color: #3498DB; }
            """)
            priority_spin.setToolTip(f"Priority for {node_type} nodes (0.0 = lowest, 1.0 = highest)")

            self.priority_spinboxes[node_type] = priority_spin

            type_group.addWidget(type_label)
            type_group.addWidget(priority_spin)
            type_group.addStretch()
            sidebar_layout.addLayout(type_group)

        separator4 = QFrame()
        separator4.setFrameShape(QFrame.HLine)
        separator4.setStyleSheet("QFrame { color: #E8ECED; }")
        sidebar_layout.addWidget(separator4)

        # Excluded Nodes
        excluded_title = QLabel("Excluded Nodes")
        excluded_title.setStyleSheet("""
            QLabel {
                font-size: 14px; font-weight: 700; color: #2C3E50;
                background: transparent; padding-top: 10px; padding-bottom: 10px;
            }
        """)
        sidebar_layout.addWidget(excluded_title)

        excluded_label = QLabel("Node IDs to exclude (comma-separated):")
        excluded_label.setStyleSheet("""
            QLabel {
                font-size: 11px; font-weight: 600;
                color: #7F8C8D; background: transparent;
            }
        """)
        sidebar_layout.addWidget(excluded_label)

        self.excluded_nodes_input = QLineEdit()
        self.excluded_nodes_input.setPlaceholderText("e.g., 1, 5, 10")
        self.excluded_nodes_input.setStyleSheet("""
            QLineEdit {
                background-color: white; border: 2px solid #E8ECED;
                border-radius: 4px; padding: 6px 10px;
                font-size: 11px; color: #2C3E50;
            }
            QLineEdit:focus { border-color: #3498DB; }
        """)
        self.excluded_nodes_input.setToolTip("Enter node IDs separated by commas. These nodes will be excluded from the MDS solution.")
        sidebar_layout.addWidget(self.excluded_nodes_input)

        excluded_info = QLabel("Leave empty to include all nodes")
        excluded_info.setStyleSheet("""
            QLabel {
                font-size: 9px; color: #95A5A6;
                background: transparent; font-style: italic;
            }
        """)
        sidebar_layout.addWidget(excluded_info)

        sidebar_layout.addStretch()
        scroll_area.setWidget(sidebar_frame)

        return scroll_area

    def browse_json(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select a JSON file (graph)",
            str(Path.home()),
            "JSON Files (*.json);;All Files (*)"
        )

        if file_path:
            self.json_path = file_path
            file_name = Path(file_path).name
            self.json_input.setText(file_name)
            self.json_input.setToolTip(file_path)
            self.json_input.setStyleSheet("""
                QLabel {
                    font-size: 11px; color: #2C3E50; background: transparent;
                    padding: 10px; border: 2px solid #3498DB;
                    border-radius: 4px; background-color: #EBF5FB; min-height: 40px;
                }
                QLabel:hover {
                    border-color: #2980B9; background-color: #D6EAF8;
                }
            """)
            self.load_graph()

    def browse_csv(self):
        file_path, _ = QFileDialog.getOpenFileName(
            self,
            "Select a CSV file (optional)",
            str(Path.home()),
            "CSV Files (*.csv);;All Files (*)"
        )

        if file_path:
            self.csv_path = file_path
            file_name = Path(file_path).name
            self.csv_input.setText(file_name)
            self.csv_input.setToolTip(file_path)
            self.csv_input.setStyleSheet("""
                QLabel {
                    font-size: 11px; color: #2C3E50; background: transparent;
                    padding: 10px; border: 2px solid #95A5A6;
                    border-radius: 4px; background-color: #F8F9FA; min-height: 40px;
                }
                QLabel:hover {
                    border-color: #7F8C8D; background-color: #ECF0F1;
                }
            """)
            if self.json_path:
                self.load_graph()
        else:
            self.csv_path = None
            self.csv_input.setText("Click to select a CSV file")
            self.csv_input.setToolTip("")
            self.csv_input.setStyleSheet("""
                QLabel {
                    font-size: 11px; color: #95A5A6; background: transparent;
                    padding: 10px; border: 2px dashed #BDC3C7;
                    border-radius: 4px; min-height: 40px;
                }
                QLabel:hover {
                    border-color: #95A5A6; background-color: #F8F9FA; color: #7F8C8D;
                }
            """)

    def load_graph(self):
        if not self.json_path:
            QMessageBox.warning(self, "Error", "Please select a JSON file.")
            return

        try:
            with open(self.json_path, 'r', encoding='utf-8') as f:
                self.graph_data = json.load(f)

            if 'nodes' not in self.graph_data:
                QMessageBox.warning(
                    self, "Invalid Format",
                    "The JSON file must contain a 'nodes' key."
                )
                return

            if self.csv_path:
                try:
                    import pandas as pd
                    csv_data = pd.read_csv(self.csv_path)
                    print(f"CSV loaded: {len(csv_data)} rows")
                except Exception as e:
                    QMessageBox.warning(
                        self, "CSV Error",
                        f"Unable to load CSV file: {str(e)}"
                    )

            self.graph_widget.load_data(self.graph_data)
            self.stats_widget.set_graph_widget(self.graph_widget)
            self.stats_widget.update_stats(self.graph_data)

            self.stats_widget.calc_atten_button.setEnabled(True)
            has_attenuations = bool(
                'attenuations' in self.graph_data and
                self.graph_data.get('attenuations') and
                len(self.graph_data.get('attenuations', {})) > 0
            )
            self.stats_widget.solve_mds_button.setEnabled(has_attenuations)
            self.stats_widget.view_results_button.setEnabled(has_attenuations)

            try:
                self.stats_widget.calculate_attenuations_requested.disconnect(self.calculate_attenuations)
            except (TypeError, RuntimeError):
                pass
            try:
                self.stats_widget.solve_mds_requested.disconnect(self.solve_mds)
            except (TypeError, RuntimeError):
                pass
            try:
                self.stats_widget.config_analysis_button.clicked.disconnect()
            except (TypeError, RuntimeError):
                pass
            try:
                self.stats_widget.view_results_requested.disconnect(self.show_attenuation_results)
            except (TypeError, RuntimeError):
                pass
            self.stats_widget.calculate_attenuations_requested.connect(self.calculate_attenuations)
            self.stats_widget.solve_mds_requested.connect(self.solve_mds)
            self.stats_widget.config_analysis_button.clicked.connect(self.show_config_analysis_dialog)
            self.stats_widget.view_results_requested.connect(self.show_attenuation_results)

            try:
                self.graph_widget.node_selection_changed.disconnect(self.on_node_selection_changed)
            except (TypeError, RuntimeError):
                pass
            self.graph_widget.node_selection_changed.connect(self.on_node_selection_changed)

        except json.JSONDecodeError as e:
            QMessageBox.critical(
                self, "JSON Error",
                f"The JSON file is invalid:\n{str(e)}"
            )
        except FileNotFoundError:
            QMessageBox.critical(
                self, "File Not Found",
                f"The file could not be found:\n{self.json_path}"
            )
        except Exception as e:
            QMessageBox.critical(
                self, "Error",
                f"An error occurred while loading:\n{str(e)}"
            )

    def on_node_selection_changed(self, selected_nodes):
        self.stats_widget.update_selection(selected_nodes)

    def calculate_attenuations(self):
        if not self.json_path or not self.csv_path:
            QMessageBox.warning(
                self, "Missing Files",
                "Please select both JSON and CSV files to calculate attenuations."
            )
            return

        current_data = self.graph_widget.data if self.graph_widget.data else self.graph_data
        if not current_data:
            QMessageBox.warning(self, "Error", "No graph data available.")
            return

        self.stats_widget.calc_atten_button.setEnabled(False)
        self.stats_widget.progress_bar.setVisible(True)
        self.stats_widget.progress_bar.setValue(0)
        self.stats_widget.status_label.setText("Calculating attenuations...")

        self.atten_worker = AttenuationWorker(current_data, self.csv_path, self.attenuation_config)
        self.atten_worker.progress.connect(self.on_attenuation_progress)
        self.atten_worker.finished.connect(self.on_attenuation_finished)
        self.atten_worker.error.connect(self.on_attenuation_error)
        self.atten_worker.start()

    def show_config_analysis_dialog(self):
        dialog = AttenuationConfigDialog(self, self.attenuation_config)
        if dialog.exec() == QDialog.Accepted:
            self.attenuation_config = dialog.get_config()

    def show_attenuation_results(self):
        current_data = self.graph_widget.data if self.graph_widget.data else self.graph_data
        if not current_data:
            QMessageBox.warning(self, "Error", "No graph data available.")
            return

        if 'attenuations' not in current_data or not current_data.get('attenuations'):
            QMessageBox.warning(
                self, "No Attenuations",
                "Please calculate attenuations first before viewing results."
            )
            return

        dialog = AttenuationResultsDialog(self, current_data)
        dialog.exec()

    def solve_mds(self):
        current_data = self.graph_widget.data if self.graph_widget.data else self.graph_data
        if not current_data:
            QMessageBox.warning(self, "Error", "No graph data available.")
            return

        if 'attenuations' not in current_data or not current_data.get('attenuations'):
            QMessageBox.warning(
                self, "Missing Attenuations",
                "Please calculate attenuations first before solving MDS."
            )
            return

        max_attenuation = self.max_attenuation_spin.value()
        use_priority = self.use_priority_check.isChecked()
        solver = self.solver_combo.currentText()
        priority_weight = self.priority_weight_spin.value()

        custom_priorities = {}
        for node_type, spinbox in self.priority_spinboxes.items():
            custom_priorities[node_type] = spinbox.value()

        excluded_text = self.excluded_nodes_input.text().strip()
        excluded_node_ids = []
        if excluded_text:
            try:
                excluded_node_ids = [int(x.strip()) if x.strip().isdigit() else x.strip()
                                   for x in excluded_text.split(',') if x.strip()]
            except Exception as e:
                QMessageBox.warning(
                    self, "Invalid Input",
                    f"Invalid format for excluded nodes. Please use comma-separated node IDs.\nError: {str(e)}"
                )
                return

        self.stats_widget.solve_mds_button.setEnabled(False)
        self.stats_widget.progress_bar.setVisible(True)
        self.stats_widget.progress_bar.setValue(0)
        self.stats_widget.status_label.setText("Solving MDS...")

        self.mds_worker = MDSWorker(current_data, max_attenuation, use_priority, solver, priority_weight, custom_priorities, excluded_node_ids)
        self.mds_worker.progress.connect(self.on_mds_progress)
        self.mds_worker.finished.connect(self.on_mds_finished)
        self.mds_worker.error.connect(self.on_mds_error)
        self.mds_worker.start()

    def on_attenuation_progress(self, value, message):
        self.stats_widget.progress_bar.setValue(value)
        self.stats_widget.status_label.setText(message)

    def on_attenuation_finished(self, result_data):
        if self.graph_widget.data:
            self.graph_widget.data['attenuations'] = result_data['attenuations']
        if self.graph_data:
            self.graph_data['attenuations'] = result_data['attenuations']

        if not self.graph_widget.is_isolated and self.graph_widget.original_data:
            self.graph_widget.original_data['attenuations'] = result_data['attenuations']

        self.graph_widget.update()
        self.stats_widget.progress_bar.setVisible(False)
        self.stats_widget.status_label.setText("Attenuations calculated successfully!")
        self.stats_widget.calc_atten_button.setEnabled(True)
        self.stats_widget.solve_mds_button.setEnabled(True)
        self.stats_widget.view_results_button.setEnabled(True)

        QMessageBox.information(
            self, "Success",
            f"Attenuations calculated successfully!\n"
            f"Calculated for {len(result_data['attenuations'])} sources."
        )

    def on_attenuation_error(self, error_msg):
        self.stats_widget.progress_bar.setVisible(False)
        self.stats_widget.status_label.setText("Error calculating attenuations")
        self.stats_widget.calc_atten_button.setEnabled(True)
        QMessageBox.critical(self, "Error", f"Failed to calculate attenuations:\n{error_msg}")

    def on_mds_progress(self, value, message):
        self.stats_widget.progress_bar.setValue(value)
        self.stats_widget.status_label.setText(message)

    def on_mds_finished(self, result):
        self.stats_widget.progress_bar.setVisible(False)
        self.stats_widget.status_label.setText("MDS solved successfully!")
        self.stats_widget.solve_mds_button.setEnabled(True)

        concentrators = result.get('concentrators', [])
        QMessageBox.information(
            self, "MDS Solution",
            f"MDS solved successfully!\n"
            f"Selected {len(concentrators)} concentrators.\n"
            f"Coverage: {result.get('coverage_percentage', 0):.1f}%"
        )

        if concentrators:
            concentrator_set = set()
            for c in concentrators:
                if isinstance(c, (int, str)):
                    concentrator_set.add(c)
                elif isinstance(c, dict) and 'id' in c:
                    concentrator_set.add(c['id'])

            self.graph_widget.set_concentrators(concentrator_set)
            self.graph_widget.update()

        current_data = self.graph_widget.data if self.graph_widget.data else self.graph_data
        if current_data and concentrators:
            dialog = MDSResultsDialog(self, current_data, concentrators, result)
            dialog.exec()

    def on_mds_error(self, error_msg):
        self.stats_widget.progress_bar.setVisible(False)
        self.stats_widget.status_label.setText("Error solving MDS")
        self.stats_widget.solve_mds_button.setEnabled(True)
        QMessageBox.critical(self, "Error", f"Failed to solve MDS:\n{error_msg}")

    def center_window(self):
        screen = QApplication.primaryScreen().geometry()
        size = self.geometry()
        self.move(
            (screen.width() - size.width()) // 2,
            (screen.height() - size.height()) // 2
        )


class AttenuationConfigDialog(QDialog):

    def __init__(self, parent=None, config=None):
        super().__init__(parent)
        self.setWindowTitle("Attenuation Calculation Configuration")
        self.setMinimumWidth(600)
        self.setMinimumHeight(500)

        layout = QVBoxLayout(self)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; }")

        content = QWidget()
        content_layout = QVBoxLayout(content)
        content_layout.setSpacing(15)

        defaults = {
            'cable_correction_base': 0.85,
            'cable_correction_range': 0.15,
            'short_cable_threshold': 50.0,
            'short_path_threshold': 150.0,
            'short_cable_correction_min': 0.90,
            'short_path_correction': 0.95,
            'base_load_impedance': 100.0,
            'enable_hybrid_model': True,
            'enable_hops_correction': True,
            'hops_correction_factor': 0.98,
            'enable_mixed_cable_correction': True,
            'mixed_cable_penalty': 0.02,
            'enable_avg_length_correction': True,
            'avg_length_correction_base': 0.97,
            'enable_il_level_correction': True,
            'il_level_correction_factor': 0.995,
            'enable_section_transition_correction': True,
            'enable_path_length_nonlinear': True,
            'path_length_nonlinear_factor': 1.002,
        }

        if config:
            for key, value in defaults.items():
                if key not in config:
                    config[key] = value
        else:
            config = defaults.copy()

        self.config = config
        self.widgets = {}

        cable_group = QGroupBox("Cable Corrections")
        cable_layout = QGridLayout()
        cable_layout.setSpacing(10)

        row = 0
        for key, label, default, min_val, max_val, step in [
            ('cable_correction_base', 'Cable Correction Base', 0.85, 0.0, 1.0, 0.01),
            ('cable_correction_range', 'Cable Correction Range', 0.15, 0.0, 0.5, 0.01),
            ('short_cable_threshold', 'Short Cable Threshold (m)', 50.0, 0.0, 500.0, 1.0),
            ('short_path_threshold', 'Short Path Threshold (m)', 150.0, 0.0, 1000.0, 1.0),
        ]:
            lbl = QLabel(label + ":")
            spin = QDoubleSpinBox()
            spin.setRange(min_val, max_val)
            spin.setValue(config.get(key, default))
            spin.setSingleStep(step)
            spin.setDecimals(2 if step < 1 else 0)
            self.widgets[key] = spin
            cable_layout.addWidget(lbl, row, 0)
            cable_layout.addWidget(spin, row, 1)
            row += 1

        cable_group.setLayout(cable_layout)
        content_layout.addWidget(cable_group)

        correction_group = QGroupBox("Post-Calculation Corrections")
        correction_layout = QGridLayout()
        correction_layout.setSpacing(10)

        row = 0
        for key, label, default, min_val, max_val, step in [
            ('short_cable_correction_min', 'Short Cable Correction Min', 0.90, 0.0, 1.0, 0.01),
            ('short_path_correction', 'Short Path Correction', 0.95, 0.0, 1.0, 0.01),
            ('base_load_impedance', 'Base Load Impedance (ohm)', 100.0, 1.0, 1000.0, 1.0),
        ]:
            lbl = QLabel(label + ":")
            spin = QDoubleSpinBox()
            spin.setRange(min_val, max_val)
            spin.setValue(config.get(key, default))
            spin.setSingleStep(step)
            spin.setDecimals(2 if step < 1 else 0)
            self.widgets[key] = spin
            correction_layout.addWidget(lbl, row, 0)
            correction_layout.addWidget(spin, row, 1)
            row += 1

        correction_group.setLayout(correction_layout)
        content_layout.addWidget(correction_group)

        advanced_group = QGroupBox("Advanced Corrections")
        advanced_layout = QVBoxLayout()

        for key, label, default in [
            ('enable_hybrid_model', 'Enable Hybrid Model', True),
            ('enable_hops_correction', 'Enable Hops Correction', True),
            ('enable_mixed_cable_correction', 'Enable Mixed Cable Correction', True),
            ('enable_avg_length_correction', 'Enable Average Length Correction', True),
            ('enable_il_level_correction', 'Enable IL Level Correction', True),
            ('enable_section_transition_correction', 'Enable Section Transition Correction', True),
            ('enable_path_length_nonlinear', 'Enable Path Length Nonlinear Correction', True),
        ]:
            checkbox = QCheckBox(label)
            checkbox.setChecked(config.get(key, default))
            self.widgets[key] = checkbox
            advanced_layout.addWidget(checkbox)

        params_layout = QGridLayout()
        row = 0
        for key, label, default, min_val, max_val, step in [
            ('hops_correction_factor', 'Hops Correction Factor', 0.98, 0.9, 1.0, 0.001),
            ('mixed_cable_penalty', 'Mixed Cable Penalty (dB)', 0.02, 0.0, 0.1, 0.001),
            ('avg_length_correction_base', 'Avg Length Correction Base', 0.97, 0.9, 1.0, 0.001),
            ('il_level_correction_factor', 'IL Level Correction Factor', 0.995, 0.99, 1.0, 0.001),
            ('path_length_nonlinear_factor', 'Path Length Nonlinear Factor', 1.002, 1.0, 1.01, 0.001),
        ]:
            lbl = QLabel(label + ":")
            spin = QDoubleSpinBox()
            spin.setRange(min_val, max_val)
            spin.setValue(config.get(key, default))
            spin.setSingleStep(step)
            spin.setDecimals(3)
            self.widgets[key] = spin
            params_layout.addWidget(lbl, row, 0)
            params_layout.addWidget(spin, row, 1)
            row += 1

        advanced_layout.addLayout(params_layout)
        advanced_group.setLayout(advanced_layout)
        content_layout.addWidget(advanced_group)

        content_layout.addStretch()

        scroll.setWidget(content)
        layout.addWidget(scroll)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_config(self):
        config = {}
        for key, widget in self.widgets.items():
            if isinstance(widget, QCheckBox):
                config[key] = widget.isChecked()
            elif isinstance(widget, QDoubleSpinBox):
                config[key] = widget.value()
        return config


class AttenuationResultsDialog(QDialog):

    def __init__(self, parent=None, graph_data=None):
        super().__init__(parent)
        self.setWindowTitle("Attenuation Results Viewer")
        self.setMinimumWidth(800)
        self.setMinimumHeight(600)

        self.graph_data = graph_data
        self.attenuations = graph_data.get('attenuations', {}) if graph_data else {}

        layout = QVBoxLayout(self)

        selection_layout = QHBoxLayout()
        selection_layout.addWidget(QLabel("Source Node:"))

        self.node_combo = QComboBox()
        self.node_combo.setMinimumWidth(200)
        source_nodes = sorted([int(k) if k.isdigit() else k for k in self.attenuations.keys()])
        for node in source_nodes:
            self.node_combo.addItem(str(node), node)

        self.node_combo.currentIndexChanged.connect(self.on_node_selected)
        selection_layout.addWidget(self.node_combo)
        selection_layout.addStretch()

        self.stats_label = QLabel("")
        self.stats_label.setStyleSheet("font-weight: 600; color: #2C3E50;")
        selection_layout.addWidget(self.stats_label)

        layout.addLayout(selection_layout)

        self.table = QTableWidget()
        self.table.setColumnCount(3)
        self.table.setHorizontalHeaderLabels(["Target Node", "Attenuation (dB)", "Status"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSortingEnabled(True)
        self.table.setStyleSheet("""
            QTableWidget {
                border: 1px solid #BDC3C7; gridline-color: #ECF0F1;
                background-color: white;
            }
            QTableWidget::item { padding: 5px; }
            QTableWidget::item:selected { background-color: #3498DB; color: white; }
            QHeaderView::section {
                background-color: #34495E; color: white;
                padding: 8px; font-weight: 600; border: none;
            }
        """)
        layout.addWidget(self.table)

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        if source_nodes:
            self.on_node_selected(0)

    def on_node_selected(self, index):
        if index < 0 or not self.attenuations:
            return

        source_node = self.node_combo.currentData()
        source_str = str(source_node)

        if source_str not in self.attenuations:
            self.table.setRowCount(0)
            self.stats_label.setText("No attenuation data for this node.")
            return

        att_list = self.attenuations[source_str]

        rows_data = []
        for target_data in att_list:
            if isinstance(target_data, list) and len(target_data) >= 2:
                target = target_data[0]
                il_value = target_data[1]
                if source_node != target:
                    rows_data.append({
                        'target': target,
                        'attenuation': float(il_value)
                    })

        rows_data.sort(key=lambda x: x['attenuation'])

        self.table.setRowCount(len(rows_data))
        for row, data in enumerate(rows_data):
            target_item = QTableWidgetItem(str(data['target']))
            target_item.setData(Qt.UserRole, data['target'])
            self.table.setItem(row, 0, target_item)

            att_item = QTableWidgetItem(f"{data['attenuation']:.2f}")
            att_item.setData(Qt.UserRole, data['attenuation'])
            self.table.setItem(row, 1, att_item)

            if data['attenuation'] < 30:
                status = "Good"
                att_item.setForeground(QColor(0, 128, 0))
            elif data['attenuation'] < 50:
                status = "Acceptable"
                att_item.setForeground(QColor(184, 134, 11))
            else:
                status = "Poor"
                att_item.setForeground(QColor(139, 0, 0))

            status_item = QTableWidgetItem(status)
            self.table.setItem(row, 2, status_item)

        if rows_data:
            min_att = min(r['attenuation'] for r in rows_data)
            max_att = max(r['attenuation'] for r in rows_data)
            avg_att = sum(r['attenuation'] for r in rows_data) / len(rows_data)
            self.stats_label.setText(
                f"Count: {len(rows_data)} | "
                f"Min: {min_att:.2f} dB | "
                f"Max: {max_att:.2f} dB | "
                f"Avg: {avg_att:.2f} dB"
            )
        else:
            self.stats_label.setText("No attenuation data available.")


class MDSResultsDialog(QDialog):

    def __init__(self, parent=None, graph_data=None, concentrator_ids=None, mds_result=None):
        super().__init__(parent)
        self.setWindowTitle("MDS Solution - Selected Concentrators")
        self.setMinimumWidth(900)
        self.setMinimumHeight(600)

        self.graph_data = graph_data
        self.concentrator_ids = concentrator_ids or []
        self.mds_result = mds_result or {}

        layout = QVBoxLayout(self)

        header_layout = QHBoxLayout()
        summary_label = QLabel(
            f"<b>MDS Solution Summary</b><br>"
            f"Selected {len(self.concentrator_ids)} concentrators | "
            f"Coverage: {self.mds_result.get('coverage_percentage', 0):.1f}%"
        )
        summary_label.setStyleSheet("""
            QLabel {
                font-size: 12px; color: #2C3E50;
                background: transparent; padding: 10px;
            }
        """)
        header_layout.addWidget(summary_label)
        header_layout.addStretch()
        layout.addLayout(header_layout)

        self.table = QTableWidget()
        self.node_data_list = self._prepare_node_data()
        self.columns = []
        if self.node_data_list:
            all_keys = set()
            for node_data in self.node_data_list:
                all_keys.update(node_data.keys())

            priority_keys = ['id', 'label', 'type', 'street', 'num', 'power', 'counters', 'desc_type']
            columns = []
            for key in priority_keys:
                if key in all_keys:
                    columns.append(key)
            for key in sorted(all_keys):
                if key not in columns:
                    columns.append(key)

            self.columns = columns
            self.table.setColumnCount(len(columns))
            self.table.setHorizontalHeaderLabels([self._format_header(col) for col in columns])
        else:
            self.columns = ['id']
            self.table.setColumnCount(1)
            self.table.setHorizontalHeaderLabels(["Node ID"])

        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSortingEnabled(True)
        self.table.setStyleSheet("""
            QTableWidget {
                border: 1px solid #BDC3C7; gridline-color: #ECF0F1;
                background-color: white;
            }
            QTableWidget::item { padding: 5px; }
            QTableWidget::item:selected { background-color: #27AE60; color: white; }
            QHeaderView::section {
                background-color: #27AE60; color: white;
                padding: 8px; font-weight: 600; border: none;
            }
        """)
        layout.addWidget(self.table)

        buttons_layout = QHBoxLayout()

        download_csv_btn = QPushButton("Download CSV")
        download_csv_btn.setStyleSheet("""
            QPushButton {
                background-color: #3498DB; color: white; border: none;
                padding: 8px 16px; border-radius: 4px;
                font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #2980B9; }
        """)
        download_csv_btn.clicked.connect(self.download_csv)
        buttons_layout.addWidget(download_csv_btn)

        download_json_btn = QPushButton("Download JSON")
        download_json_btn.setStyleSheet("""
            QPushButton {
                background-color: #9B59B6; color: white; border: none;
                padding: 8px 16px; border-radius: 4px;
                font-size: 11px; font-weight: 600;
            }
            QPushButton:hover { background-color: #8E44AD; }
        """)
        download_json_btn.clicked.connect(self.download_json)
        buttons_layout.addWidget(download_json_btn)

        buttons_layout.addStretch()

        buttons = QDialogButtonBox(QDialogButtonBox.Close)
        buttons.rejected.connect(self.reject)
        buttons_layout.addWidget(buttons)

        layout.addLayout(buttons_layout)
        self._populate_table()

    def _format_header(self, key):
        return key.replace('_', ' ').title()

    def _prepare_node_data(self):
        if not self.graph_data or not self.concentrator_ids:
            return []

        nodes = self.graph_data.get('nodes', [])
        node_dict = {node.get('id'): node for node in nodes}

        node_data_list = []
        for conc_id in self.concentrator_ids:
            node = None
            for node_id, node_obj in node_dict.items():
                if node_id == conc_id or str(node_id) == str(conc_id):
                    node = node_obj
                    break

            if node:
                node_data_list.append(node.copy())
            else:
                node_data_list.append({'id': conc_id})

        return node_data_list

    def _populate_table(self):
        if not self.node_data_list:
            self.table.setRowCount(len(self.concentrator_ids))
            for row, conc_id in enumerate(self.concentrator_ids):
                item = QTableWidgetItem(str(conc_id))
                self.table.setItem(row, 0, item)
            return

        if not self.columns:
            return

        self.table.setRowCount(len(self.node_data_list))
        for row, node_data in enumerate(self.node_data_list):
            for col, key in enumerate(self.columns):
                value = node_data.get(key, '')
                if isinstance(value, (int, float)):
                    if isinstance(value, float):
                        display_value = f"{value:.2f}" if value != int(value) else str(int(value))
                    else:
                        display_value = str(value)
                else:
                    display_value = str(value) if value is not None else ''

                item = QTableWidgetItem(display_value)
                item.setData(Qt.UserRole, value)
                self.table.setItem(row, col, item)

    def download_csv(self):
        if not self.node_data_list:
            QMessageBox.warning(self, "No Data", "No data available to export.")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save CSV File",
            str(Path.home() / "mds_concentrators.csv"),
            "CSV Files (*.csv);;All Files (*)"
        )

        if not file_path:
            return

        try:
            all_keys = set()
            for node_data in self.node_data_list:
                all_keys.update(node_data.keys())

            priority_keys = ['id', 'label', 'type', 'street', 'num', 'power', 'counters', 'desc_type']
            columns = []
            for key in priority_keys:
                if key in all_keys:
                    columns.append(key)
            for key in sorted(all_keys):
                if key not in columns:
                    columns.append(key)

            with open(file_path, 'w', newline='', encoding='utf-8') as f:
                writer = csv.DictWriter(f, fieldnames=columns)
                writer.writeheader()
                for node_data in self.node_data_list:
                    row = {col: node_data.get(col, '') for col in columns}
                    writer.writerow(row)

            QMessageBox.information(self, "Success", f"CSV file saved successfully to:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save CSV file:\n{str(e)}")

    def download_json(self):
        if not self.node_data_list:
            QMessageBox.warning(self, "No Data", "No data available to export.")
            return

        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "Save JSON File",
            str(Path.home() / "mds_concentrators.json"),
            "JSON Files (*.json);;All Files (*)"
        )

        if not file_path:
            return

        try:
            export_data = {
                'mds_solution': {
                    'concentrators': self.concentrator_ids,
                    'coverage_percentage': self.mds_result.get('coverage_percentage', 0),
                    'num_concentrators': len(self.concentrator_ids)
                },
                'concentrator_nodes': self.node_data_list,
                'metadata': {
                    'export_date': datetime.now().isoformat(),
                    'total_nodes': len(self.graph_data.get('nodes', [])) if self.graph_data else 0
                }
            }

            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(export_data, f, indent=2, ensure_ascii=False)

            QMessageBox.information(self, "Success", f"JSON file saved successfully to:\n{file_path}")
        except Exception as e:
            QMessageBox.critical(self, "Error", f"Failed to save JSON file:\n{str(e)}")


class AttenuationWorker(QThread):
    progress = Signal(int, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, graph_data, csv_path, config=None):
        super().__init__()
        self.graph_data = graph_data
        self.csv_path = csv_path
        self.config = config

    def run(self):
        try:
            from src.algorithms.fully_generic_algorithm import (
                AlgorithmConfig, load_gamma_parameters, build_graph,
                H_and_IL_between
            )
            import copy

            self.progress.emit(10, "Loading parameters...")
            config = AlgorithmConfig()

            if self.config:
                for key, value in self.config.items():
                    if hasattr(config, key):
                        setattr(config, key, value)

            gamma_params = load_gamma_parameters(self.csv_path, config)

            self.progress.emit(20, "Building graph...")
            if 'config' in self.graph_data and 'freq' in self.graph_data['config']:
                config.frequency = self.graph_data['config']['freq']

            G = build_graph(self.graph_data, gamma_params, config)

            self.progress.emit(30, "Calculating attenuations...")
            all_nodes = self.graph_data.get('nodes', [])
            all_node_ids = [node.get('id') for node in all_nodes if node.get('id') is not None]

            Zs = complex(self.graph_data['config']['src_impedance'], 0)
            ZL = complex(self.graph_data['config']['dst_impedance'], 0)

            attenuations = {}
            total = len(all_node_ids)

            for idx, source in enumerate(all_node_ids):
                self.progress.emit(30 + int(60 * idx / total), f"Processing source {idx+1}/{total}...")
                att_list = []

                for target in all_node_ids:
                    if source == target:
                        continue

                    try:
                        H, IL, path, chars = H_and_IL_between(G, source, target, Zs, ZL, config)
                        att_list.append([target, float(IL)])
                    except Exception:
                        continue

                if att_list:
                    source_key = str(source) if not isinstance(source, str) else source
                    attenuations[source_key] = att_list

            self.progress.emit(100, "Done!")
            result_data = copy.deepcopy(self.graph_data)
            result_data['attenuations'] = attenuations
            self.finished.emit(result_data)

        except Exception as e:
            self.error.emit(str(e))


class MDSWorker(QThread):
    progress = Signal(int, str)
    finished = Signal(dict)
    error = Signal(str)

    def __init__(self, graph_data, max_attenuation, use_priority, solver, priority_weight=1.0, custom_priorities=None, excluded_node_ids=None):
        super().__init__()
        self.graph_data = graph_data
        self.max_attenuation = max_attenuation
        self.use_priority = use_priority
        self.solver = solver
        self.priority_weight = priority_weight
        self.custom_priorities = custom_priorities or {}
        self.excluded_node_ids = excluded_node_ids or []

    def run(self):
        try:
            import tempfile
            import json

            from src.algorithms.mds_exact import solve_mds_exact
            from src.algorithms.node_classifier import get_default_classifier, NodeClassifier

            self.progress.emit(20, "Preparing data...")

            temp_file = tempfile.NamedTemporaryFile(mode='w', suffix='.json', delete=False)
            json.dump(self.graph_data, temp_file, indent=2)
            temp_file.close()

            try:
                self.progress.emit(40, "Solving MDS...")
                classifier = get_default_classifier()

                if self.custom_priorities:
                    classifier = NodeClassifier(priority_config=self.custom_priorities)

                concentrators, results, data, coverage_matrix = solve_mds_exact(
                    temp_file.name,
                    max_attenuation=self.max_attenuation,
                    prefer_solver=self.solver,
                    node_classifier=classifier,
                    use_priority_constraints=self.use_priority,
                    priority_weight=self.priority_weight,
                    excluded_node_ids=self.excluded_node_ids if self.excluded_node_ids else None
                )

                self.progress.emit(100, "Done!")

                n_nodes = len(self.graph_data.get('nodes', []))
                coverage_percentage = (results.get('num_covered', n_nodes) / n_nodes * 100) if n_nodes > 0 else 0

                concentrator_ids = []
                nodes = self.graph_data.get('nodes', [])
                for idx in concentrators:
                    if 0 <= idx < len(nodes):
                        node_id = nodes[idx].get('id')
                        if node_id is not None:
                            concentrator_ids.append(node_id)

                result = {
                    'concentrators': concentrator_ids,
                    'concentrator_indices': concentrators,
                    'results': results,
                    'coverage_matrix': coverage_matrix.tolist() if hasattr(coverage_matrix, 'tolist') else coverage_matrix,
                    'coverage_percentage': coverage_percentage
                }

                self.finished.emit(result)

            finally:
                import os
                if os.path.exists(temp_file.name):
                    os.unlink(temp_file.name)

        except Exception as e:
            self.error.emit(str(e))


def main():
    app = QApplication(sys.argv)

    app.setApplicationName("OptiCon")
    app.setOrganizationName("Master Thesis")

    font = QFont()
    if sys.platform == "darwin":
        font.setFamily("SF Pro Text")
    elif sys.platform == "win32":
        font.setFamily("Segoe UI")
    else:
        font.setFamily("Ubuntu")
    font.setPointSize(10)
    font.setStyleHint(QFont.SansSerif)
    app.setFont(font)

    window = GraphViewerApp()
    window.show()

    sys.exit(app.exec())


if __name__ == "__main__":
    main()
