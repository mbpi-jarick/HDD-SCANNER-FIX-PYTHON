import sys
import os
import subprocess
import json
import shutil
from PyQt6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QComboBox, QPushButton, QLabel, QTabWidget, QTableWidget, QTableWidgetItem,
    QProgressBar, QFormLayout, QTextEdit, QMessageBox
)
from PyQt6.QtGui import QIcon, QColor, QFont
from PyQt6.QtCore import Qt

# --- CONFIGURATION (EDIT THIS SECTION) ---
# If smartctl is not in your system's PATH, provide the full path to the executable here.
# IMPORTANT: Use double backslashes (\\) in the path on Windows.
#
# Find the real location of smartctl.exe, it's usually in a 'bin' folder.
# Common Windows Path: "C:\\Program Files\\smartmontools\\bin\\smartctl.exe"
# Common Linux/macOS Path: "/usr/local/sbin/smartctl" or "/usr/sbin/smartctl"
#
# If you leave this as None, the script will try to find 'smartctl' in the system PATH.
SMARTCTL_PATH = "C:\\Program Files\\smartmontools\\bin\\smartctl.exe"


# --- END OF CONFIGURATION ---


# --- Backend Logic: Interacting with smartctl ---

class SmartCtlHandler:
    """
    A class to handle the interaction with the smartctl command-line utility.
    """

    def __init__(self, custom_path=None):
        """
        Initializes the handler and finds the smartctl executable.
        """
        self.smartctl_executable = self.find_executable(custom_path)
        if not self.smartctl_executable:
            error_message = (
                "smartctl command not found.\n\n"
                "Please do one of the following:\n"
                "1. Install smartmontools and ensure it's in your system's PATH.\n"
                "2. Edit this script and set the 'SMARTCTL_PATH' variable to the full path of smartctl.exe."
            )
            raise FileNotFoundError(error_message)

    def find_executable(self, custom_path):
        """
        Finds the smartctl executable. Priotizes the custom path if it exists,
        otherwise searches the system's PATH environment variable.
        """
        # 1. Check if the user-provided custom path is valid.
        if custom_path and os.path.exists(custom_path) and os.access(custom_path, os.X_OK):
            print(f"Using specified smartctl path: {custom_path}")
            return custom_path

        # 2. If custom path is not valid or not provided, search the system PATH.
        print("Custom path not found or not provided. Searching system PATH for smartctl...")
        path_from_env = shutil.which('smartctl')
        if path_from_env:
            print(f"Found smartctl in PATH: {path_from_env}")
            return path_from_env

        return None

    def get_available_drives(self):
        """
        Scans for available drives using 'smartctl --scan'.
        Returns a dictionary mapping a display name to the device path.
        """
        try:
            # The --scan-open option is more reliable on some systems
            command = [self.smartctl_executable, '--scan-open', '-j']
            result = subprocess.run(command, capture_output=True, text=True, check=True)
            scan_data = json.loads(result.stdout)

            drives = {}
            if 'devices' in scan_data:
                for device in scan_data['devices']:
                    model_name = device.get('model_name', 'Unknown Model')
                    device_path = device['name']
                    display_name = f"{device_path.split('/')[-1]} - {model_name}"
                    drives[display_name] = device_path
            return drives
        except (subprocess.CalledProcessError, json.JSONDecodeError) as e:
            print(f"Error scanning for drives: {e}")
            return {}

    def get_drive_data(self, device_path):
        """
        Retrieves all S.M.A.R.T. data for a specific drive in JSON format.
        """
        try:
            # -a: show all data, -j: output as JSON
            command = [self.smartctl_executable, '-a', '-j', device_path]
            result = subprocess.run(command, capture_output=True, text=True)

            if result.stdout:
                return json.loads(result.stdout)
            else:
                print(f"Error getting data for {device_path}: {result.stderr}")
                return None
        except (json.JSONDecodeError) as e:
            print(f"Error fetching S.M.A.R.T. data for {device_path}: {e}")
            return None


# --- Frontend GUI: PyQt6 Application ---

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()

        try:
            # Pass the configured path to the handler
            self.smart_handler = SmartCtlHandler(custom_path=SMARTCTL_PATH)
        except FileNotFoundError as e:
            QMessageBox.critical(self, "Fatal Error", str(e))
            sys.exit(1)

        self.setWindowTitle("Advanced HDD/SSD Health Checker")
        self.setGeometry(100, 100, 900, 700)
        self.setWindowIcon(QIcon.fromTheme("drive-harddisk"))

        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.main_layout = QVBoxLayout(self.central_widget)

        selection_layout = QHBoxLayout()
        self.drive_selector = QComboBox()
        self.drive_selector.setMinimumWidth(300)
        self.drive_selector.currentIndexChanged.connect(self.display_drive_info)

        refresh_button = QPushButton("Refresh Drives")
        refresh_button.clicked.connect(self.populate_drives)

        selection_layout.addWidget(QLabel("Select Drive:"))
        selection_layout.addWidget(self.drive_selector)
        selection_layout.addWidget(refresh_button)
        selection_layout.addStretch()
        self.main_layout.addLayout(selection_layout)

        self.tabs = QTabWidget()
        self.main_layout.addWidget(self.tabs)

        self.overview_tab = QWidget()
        self.smart_tab = QWidget()
        self.json_tab = QWidget()

        self.tabs.addTab(self.overview_tab, "Overview")
        self.tabs.addTab(self.smart_tab, "S.M.A.R.T. Attributes")
        self.tabs.addTab(self.json_tab, "Raw JSON Output")

        self.setup_overview_tab()
        self.setup_smart_tab()
        self.setup_json_tab()

        self.populate_drives()

    def setup_overview_tab(self):
        layout = QFormLayout(self.overview_tab)
        layout.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapAllRows)
        layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.status_label = QLabel("N/A")
        font = self.status_label.font()
        font.setPointSize(16)
        font.setBold(True)
        self.status_label.setFont(font)

        self.model_label = QLabel("N/A")
        self.serial_label = QLabel("N/A")
        self.firmware_label = QLabel("N/A")
        self.capacity_label = QLabel("N/A")
        self.power_on_label = QLabel("N/A")

        self.health_bar = QProgressBar()
        self.health_bar.setRange(0, 100)
        self.health_bar.setTextVisible(True)

        self.temperature_bar = QProgressBar()
        self.temperature_bar.setRange(0, 100)
        self.temperature_bar.setTextVisible(True)

        layout.addRow(QLabel("<b>Overall Status:</b>"), self.status_label)
        layout.addRow(QLabel("<b>Health:</b>"), self.health_bar)
        layout.addRow(QLabel("<b>Temperature:</b>"), self.temperature_bar)
        layout.addRow(QLabel("<b>Model:</b>"), self.model_label)
        layout.addRow(QLabel("<b>Serial Number:</b>"), self.serial_label)
        layout.addRow(QLabel("<b>Firmware:</b>"), self.firmware_label)
        layout.addRow(QLabel("<b>User Capacity:</b>"), self.capacity_label)
        layout.addRow(QLabel("<b>Power-On Hours:</b>"), self.power_on_label)

    def setup_smart_tab(self):
        layout = QVBoxLayout(self.smart_tab)
        self.smart_table = QTableWidget()
        self.smart_table.setColumnCount(7)
        self.smart_table.setHorizontalHeaderLabels(
            ["ID", "Attribute Name", "Value", "Worst", "Threshold", "Raw Value", "Status"])
        self.smart_table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        self.smart_table.setAlternatingRowColors(True)
        self.smart_table.horizontalHeader().setStretchLastSection(True)
        layout.addWidget(self.smart_table)

    def setup_json_tab(self):
        layout = QVBoxLayout(self.json_tab)
        self.json_output = QTextEdit()
        self.json_output.setReadOnly(True)
        self.json_output.setFont(QFont("Courier New", 10))
        layout.addWidget(self.json_output)

    def populate_drives(self):
        self.drive_selector.clear()
        self.drives = self.smart_handler.get_available_drives()
        if self.drives:
            self.drive_selector.addItems(self.drives.keys())
        else:
            self.drive_selector.addItem("No drives found")
            self.clear_all_info()

    def display_drive_info(self):
        display_name = self.drive_selector.currentText()
        if not display_name or display_name == "No drives found":
            self.clear_all_info()
            return

        device_path = self.drives[display_name]
        data = self.smart_handler.get_drive_data(device_path)

        if not data:
            QMessageBox.warning(self, "Error",
                                f"Could not retrieve S.M.A.R.T. data for {device_path}.\nThe drive may not support it, or you may need to run this application with administrator/root privileges.")
            self.clear_all_info()
            return

        self.update_overview_tab(data)
        self.update_smart_tab(data)
        self.update_json_tab(data)

    def clear_all_info(self):
        self.status_label.setText("N/A")
        self.status_label.setStyleSheet("")
        self.model_label.setText("N/A")
        self.serial_label.setText("N/A")
        self.firmware_label.setText("N/A")
        self.capacity_label.setText("N/A")
        self.power_on_label.setText("N/A")
        self.health_bar.setValue(0)
        self.health_bar.setFormat("N/A")
        self.temperature_bar.setValue(0)
        self.temperature_bar.setFormat("N/A")
        self.smart_table.setRowCount(0)
        self.json_output.clear()

    def update_overview_tab(self, data):
        self.model_label.setText(data.get('model_name', 'N/A'))
        self.serial_label.setText(data.get('serial_number', 'N/A'))
        self.firmware_label.setText(data.get('firmware_version', 'N/A'))

        if 'user_capacity' in data and data['user_capacity']['bytes'] > 0:
            gb = data['user_capacity']['bytes'] / (1024 ** 3)
            self.capacity_label.setText(f"{gb:.2f} GB ({data['user_capacity']['bytes']:,} bytes)")
        else:
            self.capacity_label.setText("N/A")

        if 'power_on_time' in data:
            hours = data['power_on_time'].get('hours', 'N/A')
            self.power_on_label.setText(f"{hours} hours")
        else:
            self.power_on_label.setText("N/A")

        if 'temperature' in data and 'current' in data['temperature']:
            temp = data['temperature']['current']
            self.temperature_bar.setValue(temp)
            self.temperature_bar.setFormat(f"{temp} °C")
            if temp > 60:
                self.temperature_bar.setStyleSheet("QProgressBar::chunk { background-color: #d32f2f; }")
            elif temp > 45:
                self.temperature_bar.setStyleSheet("QProgressBar::chunk { background-color: #fbc02d; }")
            else:
                self.temperature_bar.setStyleSheet("QProgressBar::chunk { background-color: #4caf50; }")
        else:
            self.temperature_bar.setValue(0)
            self.temperature_bar.setFormat("N/A")
            self.temperature_bar.setStyleSheet("")

        health, status_text, status_color = self.calculate_health_status(data)
        self.health_bar.setValue(health)
        self.health_bar.setFormat(f"{health}%")
        self.status_label.setText(status_text)
        self.health_bar.setStyleSheet(f"QProgressBar::chunk {{ background-color: {status_color}; }}")
        self.status_label.setStyleSheet(f"color: {status_color};")

    def calculate_health_status(self, data):
        health = 100
        status_text = "GOOD"
        status_color = "#4caf50"  # Green

        smart_passed = data.get('smart_status', {}).get('passed', True)
        if not smart_passed:
            return 0, "CRITICAL: S.M.A.R.T. check FAILED!", "#d32f2f"

        critical_attributes = {
            5: "Reallocated_Sector_Ct",
            187: "Reported_Uncorrect",
            196: "Reallocated_Event_Count",
            197: "Current_Pending_Sector",
            198: "Offline_Uncorrectable"
        }

        failing_attrs = 0
        if 'ata_smart_attributes' in data:
            for attr in data['ata_smart_attributes']['table']:
                if attr['id'] in critical_attributes and attr['raw']['value'] > 0:
                    failing_attrs += 1
                    health -= 25

        if failing_attrs > 0:
            status_text = f"WARNING: {failing_attrs} critical attribute(s) non-zero."
            status_color = "#fbc02d"  # Yellow

        if health < 50:
            status_text = "CRITICAL: Health is low. Backup data and consider replacement."
            status_color = "#d32f2f"  # Red

        health = max(0, health)
        return health, status_text, status_color

    def update_smart_tab(self, data):
        if 'ata_smart_attributes' not in data:
            self.smart_table.setRowCount(0)
            return

        attributes = data['ata_smart_attributes']['table']
        self.smart_table.setRowCount(len(attributes))

        for row, attr in enumerate(attributes):
            attr_id = QTableWidgetItem(str(attr.get('id', '')))
            name = QTableWidgetItem(attr.get('name', ''))
            value = QTableWidgetItem(str(attr.get('value', '')))
            worst = QTableWidgetItem(str(attr.get('worst', '')))
            thresh = QTableWidgetItem(str(attr.get('thresh', '')))
            raw = QTableWidgetItem(str(attr.get('raw', {}).get('string', '')))

            status_text = "OK"
            if 'when_failed' in attr and attr['when_failed'] not in ["", "Never"]:
                status_text = attr['when_failed']

            status_item = QTableWidgetItem(status_text)

            if status_text != "OK":
                for item in [attr_id, name, value, worst, thresh, raw, status_item]:
                    item.setBackground(QColor("#fbc02d"))

            self.smart_table.setItem(row, 0, attr_id)
            self.smart_table.setItem(row, 1, name)
            self.smart_table.setItem(row, 2, value)
            self.smart_table.setItem(row, 3, worst)
            self.smart_table.setItem(row, 4, thresh)
            self.smart_table.setItem(row, 5, raw)
            self.smart_table.setItem(row, 6, status_item)

        self.smart_table.resizeColumnsToContents()

    def update_json_tab(self, data):
        formatted_json = json.dumps(data, indent=4)
        self.json_output.setText(formatted_json)


if __name__ == "__main__":
    print("Attempting to run. If you see errors or no drives, try running with administrator/sudo privileges.")

    app = QApplication(sys.argv)
    window = MainWindow()
    window.show()
    sys.exit(app.exec())