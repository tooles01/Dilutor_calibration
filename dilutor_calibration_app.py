'''
dilutor_calibration.py

Loads calibration tables for each MFC (main olfa, air, vacuum) and fits linear model to each.
For the desired dilution value, calculates setpoint for air and vacuum MFCs (to match main olfa MFC).

ST 2026
'''

import os, csv
import numpy as np
import matplotlib.pyplot as plt
plt.ion()   # Enable interactive mode
import warnings
import logging

from PyQt5.QtWidgets import *
import sys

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
logger = logging.getLogger(name='main')
logger.setLevel(logging.DEBUG)
logger.propagate = False    # removes duplicate log messages
console_handler_formatter = logging.Formatter('%(asctime)s : %(levelname)s: %(message)s',datefmt='%H:%M:%S')
console_handler = logging.StreamHandler()
console_handler.setLevel(logging.DEBUG)
console_handler.setFormatter(console_handler_formatter)
logger.addHandler(console_handler)

r2_threshold = 0.99997


def load_csv(full_filepath):
    '''
    Load MFC and flowmeter values from a CSV file.
    Skips the first two header rows.

    Parameters
        full_filepath : str
            Full path to the CSV file (including file name & extension)

    Returns
        mfc_values, flowmeter_values : list of float
            Values from the first and second columns, respectively
    '''

    mfc_values = []
    flowmeter_values = []
    try:
        with open(full_filepath,newline='') as f:
            csv_reader = csv.reader(f)      # Create reader object that will process lines from f (file)
            firstLine = next(csv_reader)    # Skip over header line
            secondLine = next(csv_reader)   # Skip over second line
            
            # Load all of the values in
            for row in csv_reader:
                mfc_values.append(float(row[0]))           # First column (MFC_value)
                flowmeter_values.append(float(row[1]))     # Second column (Flowmeter_value)
    except FileNotFoundError as e:  # TODO this error shows up even if file is found: try running with 2026-10-15_vac file to fix this later
        logger.error(f"ERROR: File does not exist: {e}")
        logger.error(f"\t\t This is not going to work")

    return mfc_values,flowmeter_values

def fit_quadratic(mfc_values,flowmeter_values):
    '''
    Give it the lists of mfc_values and flowmeter_values, Fits quadratic to it
    '''

    poly2 = np.polyfit(mfc_values, flowmeter_values, 2)  # 2nd degree (quadratic) (poly2 is an array)    
    fit2 = np.poly1d(poly2)     # Create polynomial functions from the coefficients (these are polynomial class)
    
    return fit2,poly2           # array, polynomial class    

def calculate_mfc_quadratic(poly_,olfa_FM_dil_value):
    # Subtract the target value to find where polynomial equals flowmeter_reading
    # TODO 11/19/2026 error when running 987, r2 = 0.99999
    coefficients = [poly_[0],poly_[1],poly_[2] - olfa_FM_dil_value] # TODO 8/21/26 why... why are we subtracting....plz

    # Solve for x (MFC value)
    solutions = np.roots(coefficients)

    the_solution = None
    # Since it's quadratic there will be two, so pick the one that.... is between 0 and 1000
    for solution in solutions:
        if np.isreal(solution):
            if (solution > 0) and (solution < 1000):
                if the_solution is None:
                    the_solution = solution
                else:
                    return solutions
            else:
                logger.debug('\tsolution is real but not within range')
        else:
            logger.debug('\tsolution is not a real number')
    
    if the_solution is None:
        logger.error("big error: did not get any solutions")

    return the_solution

import warnings
# --- R² ---
def r_squared(y_actual, y_predicted):
    with warnings.catch_warnings():
        warnings.simplefilter("error", RuntimeWarning)
        try:
            ss_res = np.sum((y_actual - y_predicted) ** 2)
            ss_tot = np.sum((y_actual - np.mean(y_actual)) ** 2)
            return 1 - (ss_res / ss_tot)
        except RuntimeWarning:
            x=1

def calculate_section(mfc_values,flowmeter_values):
    '''
    Calculate all of the data for a given region


    Input:
        mfc values
        flowmeter values
        r2 threshold?
    
    Returns:
        mfc values for this section
        flowmeter vals for this section
        coefficients
        polynomial
        r^2 value
    '''

    mfc_vals_section = mfc_values
    flow_vals_section = flowmeter_values

    with warnings.catch_warnings():
        warnings.filterwarnings('error', message='.*Polyfit.*')
        try:
            # --- Calculate initial quadratic & R^2 for the entire dataset
            coeffs_section = np.polyfit(mfc_vals_section,flow_vals_section,2)
            poly1d_section = np.poly1d(coeffs_section)
            r2_section = r_squared(flow_vals_section, poly1d_section(mfc_vals_section))

        except np.exceptions.RankWarning as e:
            logger.warning('RankWarning: need to lower polynomial degree')
            try:
                # Need to lower the polynomial degree - this should resolve the issue
                coeffs_section = np.polyfit(mfc_vals_section,flow_vals_section,1)
                poly1d_section = np.poly1d(coeffs_section)
                r2_section = r_squared(flow_vals_section, poly1d_section(mfc_vals_section))
            # if there is another rankwarning after this... then we really have a problem
            except np.exceptions.RankWarning as e:
                logger.warning('Still have a RankWarning lol')

    # --- Remove one value from the end, recalculate R^2 until it's > the threshold
    while r2_section < r2_threshold:    # TODO 12/4/2026 get this from the app
        # Remove one mfc value and one flowmeter value from the end
        mfc_vals_section = mfc_vals_section[0:(len(mfc_vals_section)-1)]
        flow_vals_section = flow_vals_section[0:(len(flow_vals_section)-1)]

        # Check how many values are left (if we're down to 2, something prob went wrong)
        i = len(mfc_vals_section)
        if i < 2:
            logger.error('stop - something went wrong')
            raise ValueError(
                f"Something bad happened here"
            )

        # Recalculate quadratic & R^2 for the shortened dataset
        coeffs_section = np.polyfit(mfc_vals_section,flow_vals_section,2)
        poly1d_section = np.poly1d(coeffs_section)
        r2_section = r_squared(flow_vals_section,poly1d_section(mfc_vals_section))
        # TODO also calculate a linear and see if that works better
    
    # Return everything
    return mfc_vals_section,flow_vals_section,coeffs_section,poly1d_section,r2_section


def fit_piecewise_equations(mfc_values,flowmeter_values):
    '''
    New strategy
        calculate a quadratic fit
        calculate the R2
        while R2<.999
            remove points from the end
            recalculate
        
        once it's good
            this is equation [x] for range [x]
        move to the next section and do the same thing
        for as long as it takes

    Returns a list of dicts
    Each dict is a 1 section of the data
    '''
    
    # --- Initialize list of dicts for olfa
    olfa_data_list = []


    # -------------------------------------------------------------
    # --- Initial Setup
    # Convert data from list to numpy.ndarray
    mfc_values = np.array(mfc_values)
    flowmeter_values = np.array(flowmeter_values)

    # Sort data from lowest --> highest
    sort_idx = np.argsort(mfc_values)
    mfc_values = mfc_values[sort_idx]
    flowmeter_values = flowmeter_values[sort_idx]

    i = 1
    # -------------------------------------------------------------
    # --- Get the data & equations for the first section
    mfc_vals_section,flow_vals_section,coeffs_section,poly1d_section,r2_section = calculate_section(mfc_values,flowmeter_values)
    # Add this data to the olfa list of dicts
    this_section_dict = {
        "mfc_values": mfc_vals_section,
        "flowmeter_values": flow_vals_section,
        "coefficients": coeffs_section,
        "poly1d": poly1d_section,
        "r_2": r2_section
    }
    olfa_data_list.append(this_section_dict)
    mfc_vals_prev_section = mfc_vals_section
    '''
    # TEMP 11/20/2026
    # plot
    plt.figure(figsize=(12,10))
    plt.scatter(mfc_values,flowmeter_values,color='black')
    plt.xlabel('MFC setting (SCCM)')
    plt.ylabel('Flowmeter Reading')
    plt.grid(True, alpha=0.3)
    plt.xlim(-50, 1050)
    plt.ylim(ylims_int)
    x_vals = np.linspace(min(mfc_vals_section),max(mfc_vals_section),100)
    plt.plot(x_vals, poly1d_section(x_vals))
    plt.tight_layout()
    '''
    
    i=i+1    
    # -------------------------------------------------------------
    # --- Loop it
    while max(mfc_values) not in mfc_vals_prev_section:
        # -------------------------------------------------------------
        # --- Define section starting from the max value of the previous section
        # Find the maximum MFC value from the previous section & locate its index in the full dataset
        max_mfc_prev_section = max(mfc_vals_prev_section)
        index = np.where(mfc_values == max_mfc_prev_section)[0][0]  # np.where returns a tuple of arrays; use [0][0] to extract the first occurrence

        # Get data from this index onward for the next section
        mfc_values_this_region = mfc_values[index:len(mfc_values)]
        flow_values_this_region = flowmeter_values[index:len(mfc_values)]

        # -------------------------------------------------------------
        # --- Get the data & equations for this section
        mfc_vals_section,flow_vals_section,coeffs_section,poly1d_section,r2_section = calculate_section(mfc_values_this_region,flow_values_this_region)
        # Add this data to the olfa list of dicts
        this_section_dict = {
            "mfc_values": mfc_vals_section,
            "flowmeter_values": flow_vals_section,
            "coefficients": coeffs_section,
            "poly1d": poly1d_section,
            "r_2": r2_section
        }
        olfa_data_list.append(this_section_dict)
        mfc_vals_prev_section = mfc_vals_section
        '''
        # TEMP 11/20/2026
        x_vals = np.linspace(min(mfc_vals_section),max(mfc_vals_section),100)
        plt.plot(x_vals, poly1d_section(x_vals))
        '''


        '''
        if len(coeffs_section) == 3:
            logger.debug(f"\t V = {coeffs_section[0]:.6f} * SCCM² + {coeffs_section[1]:.6f} * SCCM + {coeffs_section[2]:.6f}")
        else:
            logger.debug(f"\t V = {coeffs_section[0]:.6f} * SCCM + {coeffs_section[1]:.6f}")
        '''
        i=i+1

    # The end
    # Return the LIST of DICTS
    # Each DICT is a section of data (& the corresponding equation)
    return olfa_data_list

def find_flow_value_olfa(olfa_data_list, target_value):
    '''
    Input:
        all of the sections for the main olfa MFFC
        MFC value/setting
    Returns:
        section where that MFC value happens
        equivalent flowmeter value
    '''

    for section in olfa_data_list:
        mfc_vals = section["mfc_values"]
        min_val = np.min(mfc_vals)
        max_val = np.max(mfc_vals)
        
        if min_val <= target_value <= max_val:
            # Try to find exact match
            matching_indices = np.where(mfc_vals == target_value)[0]

            if len(matching_indices) > 0:
                # Exact match found
                idx = matching_indices[0]
                flow_value = section["flowmeter_values"][idx]
            else:
                # No exact match - use the polyfit to get the flow value
                polyfit = section["poly1d"]
                flow_value = polyfit(target_value)
            return section, flow_value
    
    # Nothing matched
    all_flow = np.concatenate([s["flowmeter_values"] for s in olfa_data_list])
    raise ValueError(
        f"Flowmeter value {target_value} is outside the calibrated range "
        f"[{all_flow.min():.1f}, {all_flow.max():.1f}]. "
        f"Check units/columns in the CSV or change dilution value."
    )

def find_section(data_list, target_value):
    '''
    Input:
        all of the sections for an MFC
        flowmeter value

    Returns:
        section where that flowmeter value happens
        equivalent MFC value
    
    '''
    # Check each section to find where this flowmeter value is
    for section in data_list:
        flow_vals = section["flowmeter_values"]
        mfc_vals = section["mfc_values"]
        min_val = np.min(flow_vals)
        max_val = np.max(flow_vals)

        if min_val <= target_value <= max_val:

            # Try to find exact match (for fun)
            matching_indicies = np.where(flow_vals == target_value)[0]

            if len(matching_indicies) > 0:
                # Exact match found
                idx = matching_indicies[0]
                mfc_value = section["mfc_values"][idx]
                logger.info(f"Exact match found at index {idx}")
                logger.info(f"Corresponding flowmeter value: {mfc_value}")
            else:
                # No exact match, use the polyfit to get the MFC value
                coeffs = section["coefficients"]
                
                # now go back and calculate the quadratic
                mfc_value = calculate_mfc_quadratic(coeffs,target_value)
                # If there are two solutions... we pick the one that is within this range of mfc values
                try:
                    if len(mfc_value) > 1:
                        logger.debug('\tSelecting the mfc value that is in this range')
                        min_mfc = min(mfc_vals)
                        max_mfc = max(mfc_vals)
                        # Thoughts and prayers there are only 2
                        value1 = mfc_value[0]
                        value2 = mfc_value[1]
                        value1_in_range = min_mfc <= value1 <= max_mfc
                        value2_in_range = min_mfc <= value2 <= max_mfc
                        if value1_in_range: mfc_value = value1
                        if value2_in_range: mfc_value = value2
                except TypeError:
                    # It's a float so nothing to worry about
                    pass

            # TODO 11/12/2026 what if there are multiple sections. we need to keep going and not return this yet
            return section, mfc_value
    
    # Nothing matched
    all_flow = np.concatenate([s["flowmeter_values"] for s in data_list])
    raise ValueError( # TODO 12/4/2026 resolve this
        f"Flowmeter value {target_value} is outside the calibrated range "
        f"[{all_flow.min():.1f}, {all_flow.max():.1f}]. "
        f"Check units/columns in the CSV or change dilution value."
    )

def plot_data_with_equations(mfc_values, flowmeter_values, olfa_data_list, title, ylims):

    # --- Plot for debugging
    plt.figure(figsize=(6,5))
    plt.scatter(mfc_values,flowmeter_values)
    plt.xlabel('MFC setting (SCCM)')
    plt.ylabel('Flowmeter Reading')
    plt.title(title)
    plt.grid(True, alpha=0.3)
    plt.tight_layout()
    plt.scatter(mfc_values, flowmeter_values, color='black')
    plt.xlim(-50, 1050)
    plt.ylim(ylims)

    for section in olfa_data_list:
        mfc_vals_section = section['mfc_values']
        poly1d_section = section['poly1d']

        x_vals = np.linspace(min(mfc_vals_section),max(mfc_vals_section),100)
        plt.plot(x_vals, poly1d_section(x_vals))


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
        self.load_calibration_table(file_path_olfa,'olfa')
        self.load_calibration_table(file_path_air,'air')
        self.load_calibration_table(file_path_vac,'vac')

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
        layout.addRow(QLabel("R^2 threshold"),self.r2_widget)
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
            self.load_calibration_table(file_selected,file_type)
    
    def load_calibration_table(self, file_selected, file_type):
        """Load calibration file and show its name in the matching lineedit"""

        mfc_values,flowmeter_values = load_csv(file_selected)
        self.calibration_data[file_type]['mfc_values'] = mfc_values
        self.calibration_data[file_type]['flowmeter_values'] = flowmeter_values

        widget = self.file_widgets[file_type]
        widget.setText(os.path.basename(file_selected))
        widget.setToolTip(file_selected)

        self.file_paths[file_type] = file_selected

    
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