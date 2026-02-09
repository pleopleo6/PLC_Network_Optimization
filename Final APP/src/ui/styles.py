class AppStyles:

    @staticmethod
    def get_main_style():
        return """
            QMainWindow {
                background-color: #F5F6FA;
            }

            QWidget {
                background-color: #F5F6FA;
                color: #2C3E50;
                font-family: -apple-system, BlinkMacSystemFont, 'Helvetica Neue', Arial, sans-serif;
            }
        """

    @staticmethod
    def get_button_style():
        return """
            QPushButton {
                background-color: #3498DB;
                color: white;
                border: none;
                padding: 12px 24px;
                border-radius: 6px;
                font-size: 14px;
                font-weight: 600;
                min-width: 120px;
                letter-spacing: 0.3px;
            }

            QPushButton:hover {
                background-color: #2980B9;
            }

            QPushButton:pressed {
                background-color: #21618C;
            }

            QPushButton:disabled {
                background-color: #BDC3C7;
                color: #7F8C8D;
            }
        """

    @staticmethod
    def get_secondary_button_style():
        return """
            QPushButton {
                background-color: white;
                color: #2C3E50;
                border: 2px solid #BDC3C7;
                padding: 12px 24px;
                border-radius: 6px;
                font-size: 14px;
                font-weight: 600;
                min-width: 120px;
                letter-spacing: 0.3px;
            }

            QPushButton:hover {
                background-color: #ECF0F1;
                border-color: #95A5A6;
            }

            QPushButton:pressed {
                background-color: #D5DBDB;
            }
        """

    @staticmethod
    def get_success_button_style():
        return """
            QPushButton {
                background-color: #27AE60;
                color: white;
                border: none;
                padding: 12px 24px;
                border-radius: 6px;
                font-size: 14px;
                font-weight: 600;
                min-width: 120px;
                letter-spacing: 0.3px;
            }

            QPushButton:hover {
                background-color: #229954;
            }

            QPushButton:pressed {
                background-color: #1E8449;
            }
        """

    @staticmethod
    def get_card_style():
        return """
            QFrame {
                background-color: white;
                border-radius: 8px;
                border: 1px solid #E8ECED;
                padding: 15px;
            }
        """

    @staticmethod
    def get_input_style():
        return """
            QLineEdit, QSpinBox, QDoubleSpinBox {
                background-color: white;
                border: 2px solid #E8ECED;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 13px;
                color: #2C3E50;
            }

            QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus {
                border-color: #3498DB;
            }

            QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
                background-color: #F5F6FA;
                color: #95A5A6;
            }
        """

    @staticmethod
    def get_combo_box_style():
        return """
            QComboBox {
                background-color: white;
                border: 2px solid #E8ECED;
                border-radius: 6px;
                padding: 8px 12px;
                font-size: 13px;
                color: #2C3E50;
                min-width: 150px;
            }

            QComboBox:hover {
                border-color: #BDC3C7;
            }

            QComboBox:focus {
                border-color: #3498DB;
            }

            QComboBox::drop-down {
                border: none;
                width: 30px;
            }

            QComboBox::down-arrow {
                image: none;
                border-left: 5px solid transparent;
                border-right: 5px solid transparent;
                border-top: 6px solid #2C3E50;
                margin-right: 8px;
            }

            QComboBox QAbstractItemView {
                background-color: white;
                border: 2px solid #E8ECED;
                border-radius: 6px;
                selection-background-color: #3498DB;
                selection-color: white;
                padding: 4px;
                outline: none;
            }

            QComboBox QAbstractItemView::item {
                padding: 8px 12px;
                border-radius: 4px;
            }

            QComboBox QAbstractItemView::item:hover {
                background-color: #ECF0F1;
            }
        """

    @staticmethod
    def get_label_style():
        return """
            QLabel {
                color: #2C3E50;
                font-size: 13px;
                font-weight: 500;
                background: transparent;
                letter-spacing: 0.2px;
            }
        """

    @staticmethod
    def get_group_box_style():
        return """
            QGroupBox {
                background-color: white;
                border: 2px solid #E8ECED;
                border-radius: 8px;
                margin-top: 12px;
                padding-top: 20px;
                font-size: 15px;
                font-weight: 700;
                color: #2C3E50;
                letter-spacing: 0.3px;
            }

            QGroupBox::title {
                subcontrol-origin: margin;
                subcontrol-position: top left;
                left: 15px;
                padding: 0 5px;
                background-color: white;
            }
        """
