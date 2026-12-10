'''
dilutor_calibration_app.py

Loads calibration tables for each MFC (main olfa, air, vacuum) and fits linear model to each.
For the desired dilution value, calculates setpoint for air and vacuum MFCs (to match main olfa MFC).

ST 2026
'''

import sys, os
import numpy as np
import matplotlib.pyplot as plt
plt.ion()   # Enable interactive mode
import logging
from PyQt5.QtWidgets import *

from dilutor_calibration import *

################################
olfa_max = 1000

################################
# Where the calibration tables are stored
current_dir = os.getcwd()
file_directory = os.path.join(current_dir,'calibration_tables')
# For plotting
ylims_V = [.5, 5.5]
ylims_int = [200, 400]

################################
# Logger
logger = logging.getLogger(name='dilutor calibration app')
logger.setLevel(logging.DEBUG)
logger.propagate = False    # removes duplicate log messages
console_handler_formatter = logging.Formatter('%(asctime)s : %(levelname)s: %(message)s',datefmt='%H:%M:%S')
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)
console_handler.setFormatter(console_handler_formatter)
logger.addHandler(console_handler)

################################
# Defaults
default_olfa_file = '2026-11-19_olfa_ver1_modified3'
default_air_file = '2026-11-19_air_ver1'
default_vac_file = '2026-11-19_vac_ver1'
default_dil_value = 870
default_r2_threshold = 0.99997

class dilutor_calibration_app(QWidget):
    def __init__(self):
        super().__init__()

        # Initialize dicts for each MFC
        self.calibration_data = {}  # dict of dicts, one each for 'olfa', 'air', and 'vac'
        self.calibration_data['olfa'] = {'mfc_values': [], 'flowmeter_values': []}
        self.calibration_data['air'] = {'mfc_values': [], 'flowmeter_values': []}
        self.calibration_data['vac'] = {'mfc_values': [], 'flowmeter_values': []}

        self.generate_ui()

        # Set up the GUI
        self.plot_data_box.setEnabled(False)
        self.dilution_calculation_box.setEnabled(False)


    def generate_ui(self):

        self.create_file_select_widgets()

        '''Load in the default files'''
        file_path_olfa = os.path.join(file_directory,default_olfa_file)
        file_path_olfa = file_path_olfa + '.csv'
        file_path_air = os.path.join(file_directory,default_air_file)
        file_path_air = file_path_air + '.csv'
        file_path_vac = os.path.join(file_directory,default_vac_file)
        file_path_vac = file_path_vac + '.csv'
        mfc_values, flowmeter_values = load_csv(file_path_olfa)
        self.save_data('olfa',mfc_values,flowmeter_values)
        mfc_values, flowmeter_values = load_csv(file_path_air)
        self.save_data('air',mfc_values,flowmeter_values)
        mfc_values, flowmeter_values = load_csv(file_path_vac)
        self.save_data('vac',mfc_values,flowmeter_values)

        '''Check if values are V or int (for plotting)'''
        if max(self.calibration_data['olfa']['mfc_values']) > 100: self.ylims = ylims_int
        else: self.ylims = ylims_V

        '''Create the rest of the widgets'''
        self.create_specs_box()
        self.process_btn = QPushButton("Process data",checkable=True)
        self.process_btn.toggled.connect(self.process_data)
        self.create_plot_data_box()
        self.create_dilution_calculation_box()
        
        layout = QVBoxLayout()
        layout.addWidget(self.file_select_groupbox)
        layout.addWidget(self.specs_box)
        layout.addWidget(self.process_btn)
        layout.addWidget(self.plot_data_box)
        layout.addWidget(self.dilution_calculation_box)
        self.setLayout(layout)


    # WIDGETS
    def create_file_select_widgets(self):
        self.file_select_groupbox = QGroupBox("File Selection")

        col1 = QVBoxLayout()
        col2 = QVBoxLayout()
        col3 = QVBoxLayout()

        col1.addWidget(QLabel("Main olfa:"))
        col1.addWidget(QLabel("Air:"))
        col1.addWidget(QLabel("Vac:"))

        self.main_olfa_file_wid = QLineEdit(readOnly=True,text=default_olfa_file)
        self.air_file_wid = QLineEdit(readOnly=True,text=default_air_file)
        self.vac_file_wid = QLineEdit(readOnly=True,text=default_vac_file)

        col2.addWidget(self.main_olfa_file_wid)
        col2.addWidget(self.air_file_wid)
        col2.addWidget(self.vac_file_wid)

        self.main_olfa_file_select = QPushButton("Select File")
        self.vac_file_select = QPushButton("Select File")
        self.air_file_select = QPushButton("Select File")

        # Map each file type to its line edit
        self.file_widgets = {
            "olfa": self.main_olfa_file_wid,
            "air": self.air_file_wid,
            "vac": self.vac_file_wid,
        }
        self.file_paths = {"olfa": None, "air": None, "vac": None}
        
        # Connect all buttons to the same function
        # (_checked absorbs the bool that the clicked signal sends)
        self.main_olfa_file_select.clicked.connect(lambda _checked=False: self.load_file_btn_clicked("olfa"))
        self.air_file_select.clicked.connect(lambda _checked=False: self.load_file_btn_clicked("air"))
        self.vac_file_select.clicked.connect(lambda _checked=False: self.load_file_btn_clicked("vac"))

        col3.addWidget(self.main_olfa_file_select)
        col3.addWidget(self.air_file_select)
        col3.addWidget(self.vac_file_select)

        layout1 = QHBoxLayout()
        layout1.addLayout(col1)
        layout1.addLayout(col2)
        layout1.addLayout(col3)

        layout = QVBoxLayout()
        layout.addLayout(layout1)

        self.file_select_groupbox.setLayout(layout)

    def create_specs_box(self):
        self.specs_box = QGroupBox()

        self.r2_widget = QLineEdit(text=str(default_r2_threshold))
        self.r2_widget.setToolTip("Be careful about changing this")

        layout = QFormLayout()
        layout.addRow(QLabel("R² threshold"),self.r2_widget)
        self.specs_box.setLayout(layout)

    def create_plot_data_box(self):
        self.plot_data_box = QGroupBox("Plot data")

        self.plot_olfa_btn = QPushButton("Plot olfa")
        self.plot_air_btn = QPushButton("Plot air")
        self.plot_vac_btn = QPushButton("Plot vac")

        self.plot_olfa_btn.clicked.connect(lambda _checked=False: self.plot_data_btn_clicked("olfa"))
        self.plot_air_btn.clicked.connect(lambda _checked=False: self.plot_data_btn_clicked("air"))
        self.plot_vac_btn.clicked.connect(lambda _checked=False: self.plot_data_btn_clicked("vac"))

        layout = QHBoxLayout()
        layout.addWidget(self.plot_olfa_btn)
        layout.addWidget(self.plot_air_btn)
        layout.addWidget(self.plot_vac_btn)
        self.plot_data_box.setLayout(layout)

    def create_dilution_calculation_box(self):
        self.dilution_calculation_box = QGroupBox("Calculate MFC settings")

        self.dilution_val_wid = QLineEdit()
        self.dilution_val_wid.setText(str(default_dil_value))
        self.dilution_val_wid.setToolTip("Enter value to dilute to (SCCM)\nPLEASE only enter integer numbers")
        self.dilution_val_wid.returnPressed.connect(lambda: self.calculate_mfcs_btn.setChecked(True))

        self.calculate_mfcs_btn = QPushButton("Calculate MFC settings",checkable=True)
        self.calculate_mfcs_btn.toggled.connect(self.calculate_mfc_settings)

        row1 = QHBoxLayout()
        row1.addWidget(QLabel("Dilution value:"))
        row1.addWidget(self.dilution_val_wid)
        row1.addWidget(self.calculate_mfcs_btn)

        # MFC settings widgets
        self.air_exact_wid = QLineEdit(readOnly=True,toolTip="Air MFC exact calculation")
        self.vac_exact_wid = QLineEdit(readOnly=True,toolTip="Vac MFC exact calculation")
        self.air_setting_wid = QLineEdit(readOnly=True,toolTip="Air MFC rounded calculation")
        self.vac_setting_wid = QLineEdit(readOnly=True,toolTip="Vac MFC rounded calculation")
        self.air_plot_btn = QPushButton("See the plot",toolTip="Plot Air MFC calculation")
        self.vac_plot_btn = QPushButton("See the plot",toolTip="Plot Vac MFC calculation")
        self.air_plot_btn.clicked.connect(self.plot_air_calculation)
        self.vac_plot_btn.clicked.connect(self.plot_vac_calculation)

        mfc_layout = QGridLayout()
        mfc_layout.addWidget(QLabel("Air"),1,0)
        mfc_layout.addWidget(QLabel("Vac"),2,0)
        mfc_layout.addWidget(QLabel("Exact calculation"),0,1)
        mfc_layout.addWidget(self.air_exact_wid,1,1)
        mfc_layout.addWidget(self.vac_exact_wid,2,1)
        mfc_layout.addWidget(self.air_setting_wid,1,2)
        mfc_layout.addWidget(self.vac_setting_wid,2,2)
        mfc_layout.addWidget(self.air_plot_btn,1,3)
        mfc_layout.addWidget(self.vac_plot_btn,2,3)
        mfc_layout.addWidget(QLabel("Set MFC to"),0,2)

        layout = QVBoxLayout()
        layout.addLayout(row1)
        layout.addLayout(mfc_layout)
        self.dilution_calculation_box.setLayout(layout)


    # LOAD FILES IN
    def load_file_btn_clicked(self,file_type):
        """Open file select dialog & load file for the given file_type ('olfa','air','vac')"""

        # Open file select dialog
        dlg = QFileDialog()
        dlg.setFileMode(QFileDialog.ExistingFile)   # The name of a single existing file
        dlg.setNameFilter("CSV Files (*.csv)")      # Set file filter to .csv

        # Load the calibration file
        if dlg.exec_():
            file_selected = dlg.selectedFiles()[0]
            logger.debug(f"User has selected {file_type} file: {file_selected}")
            # Load the data
            mfc_values, flowmeter_values = load_csv(file_selected)
            # Save the data
            self.save_data(file_type,mfc_values,flowmeter_values)
            self.file_paths[file_type] = file_selected
            # Update the widget
            widget = self.file_widgets[file_type]
            widget.setText(os.path.basename(file_selected))
            widget.setToolTip(file_selected)            
    
    def save_data(self,file_type,mfc_values,flowmeter_values):
        self.calibration_data[file_type]['mfc_values'] = mfc_values
        self.calibration_data[file_type]['flowmeter_values'] = flowmeter_values

    
    # PROCESS DATA
    def process_data(self,checked):
        if checked:
            self.process_btn.setText("Select different files")
            self.file_select_groupbox.setEnabled(False)
            self.specs_box.setEnabled(False)
            self.plot_data_box.setEnabled(True)
            self.dilution_calculation_box.setEnabled(True)

            # Get the equations for each file
            olfa_equations = fit_piecewise_equations(self.calibration_data['olfa']['mfc_values'],self.calibration_data['olfa']['flowmeter_values'])
            air_equations = fit_piecewise_equations(self.calibration_data['air']['mfc_values'],self.calibration_data['air']['flowmeter_values'])
            vac_equations = fit_piecewise_equations(self.calibration_data['vac']['mfc_values'],self.calibration_data['vac']['flowmeter_values'])

            self.calibration_data['olfa']['equations'] = olfa_equations
            self.calibration_data['air']['equations'] = air_equations
            self.calibration_data['vac']['equations'] = vac_equations

            logger.info("Calculated equations for selected files")
        
        else:
            self.process_btn.setText("Process data")
            self.file_select_groupbox.setEnabled(True)
            self.specs_box.setEnabled(True)
            self.plot_data_box.setEnabled(False)
            self.dilution_calculation_box.setEnabled(False)

            logger.debug("Select different files")


    # PLOT DATA
    def plot_data_btn_clicked(self, file_type):
        logger.debug(f"Plotting {file_type} data")
        mfc_values = self.calibration_data[file_type]['mfc_values']
        flowmeter_values = self.calibration_data[file_type]['flowmeter_values']
        equations = self.calibration_data[file_type]['equations']

        plot_data_with_equations(mfc_values,flowmeter_values,equations,title=file_type,ylims=self.ylims)


    # CALCULATE DILUTION VALUES
    def calculate_mfc_settings(self, checked):
        if checked:
            self.calculate_mfcs_btn.setText("Select different dilution value")
            self.dilution_val_wid.setEnabled(False)
            logger.info(f"Calculating MFC settings for {self.dilution_val_wid.text()} SCCM dilution")

            self.dilution_value = float(self.dilution_val_wid.text())

            # Get the olfa flowmeter value at the number we want to dilute to
            self.olfa_section, self.olfa_FM_dil_value = find_flow_value_olfa(self.calibration_data["olfa"]["equations"],self.dilution_value)

            # Calculate the air MFC value
            self.air_section, self.air_mfc_value = find_section(self.calibration_data["air"]["equations"],self.olfa_FM_dil_value)
            self.air_exact_wid.setText(str(round(self.air_mfc_value,2)))
            self.air_setting_wid.setText(str(round(self.air_mfc_value)))

            # Calculate the vac MFC value
            self.olfa_mfc_val_to_plug_in = olfa_max - self.dilution_value
            self.olfa_section_vac, self.vac_fm_value = find_flow_value_olfa(self.calibration_data["olfa"]["equations"],self.olfa_mfc_val_to_plug_in)
            self.vac_section, self.vac_mfc_value = find_section(self.calibration_data["vac"]["equations"], self.vac_fm_value)
            self.vac_exact_wid.setText(str(round(self.vac_mfc_value,2)))
            self.vac_setting_wid.setText(str(round(self.vac_mfc_value)))

        else:
            # Just reset the GUI
            self.calculate_mfcs_btn.setText("Calculate MFC settings")
            self.dilution_val_wid.setEnabled(True)
    
    def plot_air_calculation(self):
        fig1, (ax1,ax2) = plt.subplots(1,2, figsize=(12,5),sharex=True)
        fig1.canvas.manager.set_window_title('Air MFC Setting')
        mfc_values = self.calibration_data["olfa"]["mfc_values"]
        flowmeter_values = self.calibration_data["olfa"]["flowmeter_values"]
        ax1.scatter(mfc_values,flowmeter_values,color='r')
        ax1.set_xlabel('MFC setting (SCCM)')
        ax1.set_ylabel('Flowmeter Reading')
        ax1.set_title('Olfa MFC Calibration')
        ax1.grid(True)
        ax1.set_xlim(-50, 1050)
        ax1.set_ylim(self.ylims)
        # Plot the olfa curve for the section
        olfa_mfc_vals_section = self.olfa_section['mfc_values']
        olfa_poly1d_section = self.olfa_section['poly1d']
        x_vals_olfa = np.linspace(min(olfa_mfc_vals_section),max(olfa_mfc_vals_section),100)
        ax1.plot(x_vals_olfa,olfa_poly1d_section(x_vals_olfa),color='k')
        # Plot horizontal and vertical lines at the dilution value
        ax1.axhline(y=self.olfa_FM_dil_value,color='k',label=f'{self.dilution_value} SCCM = {round(self.olfa_FM_dil_value,2)} int')
        ax1.axvline(x=self.dilution_value,color='k')

        mfc_air = self.calibration_data["air"]["mfc_values"]
        flowmeter_air = self.calibration_data["air"]["flowmeter_values"]
        ax2.scatter(mfc_air,flowmeter_air,color='b')
        ax2.set_xlabel('MFC setting (SCCM)')
        ax2.set_ylabel('Flowmeter Reading')
        ax2.set_title('Air MFC Calibration')
        ax2.grid(True)
        ax2.set_xlim(-50, 1050)
        ax2.set_ylim(self.ylims)
        # Plot the air curve for the section
        air_mfc_vals_section = self.air_section['mfc_values']
        air_poly1d_section = self.air_section['poly1d']
        x_vals_air = np.linspace(min(air_mfc_vals_section),max(air_mfc_vals_section),100)
        ax2.plot(x_vals_air,air_poly1d_section(x_vals_air),color='k')
        # Plot horizontal and vertical lines at the dilution value
        ax2.axhline(y=self.olfa_FM_dil_value,color='k',label=f'{round(self.olfa_FM_dil_value,2)} int ---> set MFC to {round(self.air_mfc_value,1)} SCCM')
        ax2.axvline(x=self.air_mfc_value,color='k')

        ax1.legend(loc='upper left')
        ax2.legend(loc='upper left')
        fig1.tight_layout()

    def plot_vac_calculation(self):
        fig1, (ax1,ax2) = plt.subplots(1,2, figsize=(12,5),sharex=True)#,sharey=True)
        fig1.canvas.manager.set_window_title('Vac MFC Setting')

        mfc_values = self.calibration_data["olfa"]["mfc_values"]
        flowmeter_values = self.calibration_data["olfa"]["flowmeter_values"]
        ax1.scatter(mfc_values,flowmeter_values,color='r')
        ax1.set_xlabel('MFC setting (SCCM)')
        ax1.set_ylabel('Flowmeter Reading')
        ax1.set_title('Olfa MFC Calibration')
        ax1.grid(True)
        ax1.set_xlim(-50, 1050)
        ax1.set_ylim(self.ylims)
        # Plot the olfa curve for the section
        olfa_mfc_vals_section = self.olfa_section_vac['mfc_values']
        olfa_poly1d_section = self.olfa_section_vac['poly1d']
        x_vals_olfa = np.linspace(min(olfa_mfc_vals_section),max(olfa_mfc_vals_section),100)
        ax1.plot(x_vals_olfa,olfa_poly1d_section(x_vals_olfa),color='k')
        # Plot horizontal and vertical lines at the dilution value
        ax1.axhline(y=self.olfa_FM_dil_value,color='k',label=f'{self.dilution_value} SCCM = {round(self.olfa_FM_dil_value,2)} int')
        ax1.axvline(x=self.dilution_value,color='k')
        # Put another vertical/horizontal at the negative dilution value
        ax1.axhline(y=self.olfa_FM_dil_value,color='k')
        ax1.axvline(x=self.olfa_mfc_val_to_plug_in,color='k',label=f'{self.olfa_mfc_val_to_plug_in} SCCM = {round(self.vac_fm_value,2)}')

        mfc_vac = self.calibration_data["vac"]["mfc_values"]
        flowmeter_vac = self.calibration_data["vac"]["flowmeter_values"]
        ax2.scatter(mfc_vac,flowmeter_vac,color='g')
        ax2.set_xlabel('MFC setting (SCCM)')
        ax2.set_ylabel('Flowmeter Reading')
        ax2.set_title('Vac MFC Calibration')
        ax2.grid(True)
        ax2.set_ylim(self.ylims)

        # Plot the vac curve for the section
        vac_mfc_vals_section = self.vac_section['mfc_values']
        vac_poly1d_section = self.vac_section['poly1d']
        x_vals_vac = np.linspace(min(vac_mfc_vals_section),max(vac_mfc_vals_section),100)
        ax2.plot(x_vals_vac,vac_poly1d_section(x_vals_vac),color='g')
        # Plot horizontal and vertical lines at the dilution value
        ax2.axhline(y=self.olfa_FM_dil_value,color='k',label=f'{round(self.olfa_FM_dil_value,2)} int ---> set MFC to {round(self.vac_mfc_value,1)} SCCM')
        ax2.axvline(x=self.vac_mfc_value,color='k')

        ax1.legend(loc='upper left')
        ax2.legend(loc='upper left')
        fig1.tight_layout()


if __name__ == "__main__":
    app1 = QApplication(sys.argv)
    theWindow = dilutor_calibration_app()
    theWindow.show()
    theWindow.setWindowTitle("Dilutor calibration app")
    sys.exit(app1.exec_())