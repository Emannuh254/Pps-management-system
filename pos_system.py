import sys
import sqlite3
from datetime import datetime
from PySide6.QtWidgets import (
    QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QTableWidget, QTableWidgetItem, QPushButton, QLineEdit, QLabel,
    QDialog, QFormLayout, QMessageBox, QComboBox, QSpinBox,
    QDoubleSpinBox, QSplitter, QHeaderView, QAbstractItemView,
    QDialogButtonBox, QStackedWidget, QMenuBar, QTextEdit
)
from PySide6.QtCore import Qt, QDate
from PySide6.QtGui import QFont, QAction, QIcon

# --- DATABASE SETUP ---
# It's good practice to have a dedicated class for all database operations.
# This separates the data logic from the UI logic.

class DatabaseManager:
    def __init__(self, db_name="inventory_pos.db"):
        self.db_name = db_name
        self.conn = sqlite3.connect(self.db_name)
        self.cursor = self.conn.cursor()
        self.setup_database()

    def setup_database(self):
        # Creates tables if they don't exist.
        # Users table for login
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            password TEXT NOT NULL,
            role TEXT NOT NULL
        )
        """)
        # Products table for inventory
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            barcode TEXT UNIQUE,
            price REAL NOT NULL,
            cost REAL NOT NULL,
            stock INTEGER NOT NULL
        )
        """)
        # Sales table to record transactions
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS sales (
            id INTEGER PRIMARY KEY,
            timestamp TEXT NOT NULL,
            total REAL NOT NULL,
            cashier_id INTEGER,
            FOREIGN KEY (cashier_id) REFERENCES users (id)
        )
        """)
        # Sale items table to link products to sales
        self.cursor.execute("""
        CREATE TABLE IF NOT EXISTS sale_items (
            id INTEGER PRIMARY KEY,
            sale_id INTEGER,
            product_id INTEGER,
            quantity INTEGER,
            price_at_sale REAL,
            FOREIGN KEY (sale_id) REFERENCES sales (id),
            FOREIGN KEY (product_id) REFERENCES products (id)
        )
        """)
        self.conn.commit()

        # Add a default admin user if no users exist
        if not self.get_users():
            self.add_user("admin", "password", "admin")
            self.add_user("cashier", "cashier", "cashier")
            # Add some sample products
            self.add_product("Sample Laptop", "111111", 50000, 40000, 10)
            self.add_product("Sample Mouse", "222222", 1500, 1000, 50)
            self.add_product("Sample Keyboard", "333333", 3000, 2500, 30)


    # --- USER METHODS ---
    def add_user(self, username, password, role):
        self.cursor.execute("INSERT INTO users (username, password, role) VALUES (?, ?, ?)",
                            (username, password, role))
        self.conn.commit()

    def get_users(self):
        self.cursor.execute("SELECT id, username, password, role FROM users")
        return self.cursor.fetchall()

    # --- PRODUCT METHODS ---
    def add_product(self, name, barcode, price, cost, stock):
        try:
            self.cursor.execute(
                "INSERT INTO products (name, barcode, price, cost, stock) VALUES (?, ?, ?, ?, ?)",
                (name, barcode, price, cost, stock)
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False # Barcode already exists

    def get_all_products(self):
        self.cursor.execute("SELECT id, name, barcode, price, cost, stock FROM products ORDER BY name")
        return self.cursor.fetchall()

    def update_product(self, product_id, name, barcode, price, cost, stock):
        try:
            self.cursor.execute(
                "UPDATE products SET name = ?, barcode = ?, price = ?, cost = ?, stock = ? WHERE id = ?",
                (name, barcode, price, cost, stock, product_id)
            )
            self.conn.commit()
            return True
        except sqlite3.IntegrityError:
            return False # Barcode already exists on another product

    def delete_product(self, product_id):
        self.cursor.execute("DELETE FROM products WHERE id = ?", (product_id,))
        self.conn.commit()

    def get_product_by_barcode(self, barcode):
        self.cursor.execute("SELECT id, name, price, stock FROM products WHERE barcode = ?", (barcode,))
        return self.cursor.fetchone()

    def search_product_by_name(self, name):
        self.cursor.execute("SELECT id, name, price, stock FROM products WHERE name LIKE ?", (f'%{name}%',))
        return self.cursor.fetchall()

    # --- SALES METHODS ---
    def record_sale(self, cart_items, total, cashier_id):
        # cart_items is a list of dictionaries: [{'product_id': 1, 'quantity': 2, 'price': 50}, ...]
        timestamp = datetime.now().strftime('%Y-%m-%d %H:%M:%S')
        try:
            # Insert into sales table
            self.cursor.execute("INSERT INTO sales (timestamp, total, cashier_id) VALUES (?, ?, ?)",
                                (timestamp, total, cashier_id))
            sale_id = self.cursor.lastrowid

            # Insert each item into sale_items table and update stock
            for item in cart_items:
                self.cursor.execute(
                    "INSERT INTO sale_items (sale_id, product_id, quantity, price_at_sale) VALUES (?, ?, ?, ?)",
                    (sale_id, item['product_id'], item['quantity'], item['price'])
                )
                # Deduct stock
                self.cursor.execute(
                    "UPDATE products SET stock = stock - ? WHERE id = ?",
                    (item['quantity'], item['product_id'])
                )
            
            self.conn.commit()
            return True
        except Exception as e:
            print(f"Error recording sale: {e}")
            self.conn.rollback()
            return False

    def get_sales_summary(self, date_from, date_to):
        self.cursor.execute(
            "SELECT timestamp, total FROM sales WHERE date(timestamp) BETWEEN ? AND ?",
            (date_from.toString('yyyy-MM-dd'), date_to.toString('yyyy-MM-dd'))
        )
        return self.cursor.fetchall()

    def get_low_stock_products(self, threshold=10):
        self.cursor.execute("SELECT name, stock FROM products WHERE stock < ?", (threshold,))
        return self.cursor.fetchall()

    def close(self):
        self.conn.close()


# --- UI DIALOGS ---
# Dialogs are separate windows used for specific tasks like adding a product.

class AddProductDialog(QDialog):
    def __init__(self, db_manager, product_data=None, parent=None):
        super().__init__(parent)
        self.db_manager = db_manager
        self.product_data = product_data # If provided, we are in "edit" mode
        self.setWindowTitle("Edit Product" if self.product_data else "Add New Product")
        self.init_ui()

    def init_ui(self):
        layout = QFormLayout(self)

        self.name_input = QLineEdit()
        self.barcode_input = QLineEdit()
        self.price_input = QDoubleSpinBox()
        self.price_input.setRange(0, 1000000)
        self.price_input.setPrefix("KSh ")
        self.cost_input = QDoubleSpinBox()
        self.cost_input.setRange(0, 1000000)
        self.cost_input.setPrefix("KSh ")
        self.stock_input = QSpinBox()
        self.stock_input.setRange(0, 10000)

        layout.addRow("Product Name:", self.name_input)
        layout.addRow("Barcode:", self.barcode_input)
        layout.addRow("Selling Price:", self.price_input)
        layout.addRow("Cost Price:", self.cost_input)
        layout.addRow("Stock Quantity:", self.stock_input)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self.save_product)
        buttons.rejected.connect(self.reject)
        layout.addRow(buttons)

        if self.product_data:
            # Populate fields if editing
            self.name_input.setText(self.product_data[1])
            self.barcode_input.setText(self.product_data[2])
            self.price_input.setValue(self.product_data[3])
            self.cost_input.setValue(self.product_data[4])
            self.stock_input.setValue(self.product_data[5])

    def save_product(self):
        name = self.name_input.text()
        barcode = self.barcode_input.text()
        price = self.price_input.value()
        cost = self.cost_input.value()
        stock = self.stock_input.value()

        if not name:
            QMessageBox.warning(self, "Input Error", "Product name cannot be empty.")
            return

        if self.product_data: # Edit mode
            success = self.db_manager.update_product(self.product_data[0], name, barcode, price, cost, stock)
            msg = "Product updated successfully!" if success else "Error: Barcode already exists."
        else: # Add mode
            success = self.db_manager.add_product(name, barcode, price, cost, stock)
            msg = "Product added successfully!" if success else "Error: Barcode already exists."
        
        if success:
            self.accept()
        else:
            QMessageBox.critical(self, "Database Error", msg)


# --- MAIN APPLICATION WINDOW ---
# This is the central hub of the application after login.

class MainWindow(QMainWindow):
    def __init__(self, user_role, db_manager):
        super().__init__()
        self.user_role = user_role
        self.db_manager = db_manager
        self.setWindowTitle("Stock & POS System")
        self.setGeometry(100, 100, 1200, 800)

        # Central Widget and Stack
        self.central_widget = QWidget()
        self.setCentralWidget(self.central_widget)
        self.stack = QStackedWidget()
        
        # Create UI pages
        self.dashboard_page = DashboardPage(self.db_manager)
        self.inventory_page = InventoryPage(self.db_manager)
        self.pos_page = POSPage(self.db_manager, self.user_role)
        self.reports_page = ReportsPage(self.db_manager)

        # Add pages to stack
        self.stack.addWidget(self.dashboard_page)
        self.stack.addWidget(self.inventory_page)
        self.stack.addWidget(self.pos_page)
        self.stack.addWidget(self.reports_page)
        
        # Layout
        main_layout = QHBoxLayout(self.central_widget)
        main_layout.addWidget(self.stack)
        
        # Create Menu Bar
        self.create_menu_bar()

        # Show dashboard by default
        self.stack.setCurrentWidget(self.dashboard_page)

    def create_menu_bar(self):
        menubar = self.menuBar()
        
        # File Menu
        file_menu = menubar.addMenu('File')
        
        logout_action = QAction('Logout', self)
        logout_action.triggered.connect(self.logout)
        file_menu.addAction(logout_action)
        
        exit_action = QAction('Exit', self)
        exit_action.triggered.connect(self.close)
        file_menu.addAction(exit_action)

        # Navigation Menu
        nav_menu = menubar.addMenu('Navigation')
        
        dashboard_action = QAction('Dashboard', self)
        dashboard_action.triggered.connect(lambda: self.stack.setCurrentWidget(self.dashboard_page))
        nav_menu.addAction(dashboard_action)

        inventory_action = QAction('Inventory', self)
        inventory_action.triggered.connect(lambda: self.stack.setCurrentWidget(self.inventory_page))
        nav_menu.addAction(inventory_action)
        
        pos_action = QAction('Point of Sale', self)
        pos_action.triggered.connect(lambda: self.stack.setCurrentWidget(self.pos_page))
        nav_menu.addAction(pos_action)
        
        reports_action = QAction('Reports', self)
        reports_action.triggered.connect(lambda: self.stack.setCurrentWidget(self.reports_page))
        nav_menu.addAction(reports_action)

    def logout(self):
        self.close()
        login_window.show()


# --- UI PAGES (Widgets) ---
# Each "page" of the application is a separate widget.

class DashboardPage(QWidget):
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Dashboard"))
        
        # Dashboard metrics
        self.total_products_label = QLabel("Total Products: 0")
        self.low_stock_label = QLabel("Low Stock Items: 0")
        self.todays_sales_label = QLabel("Today's Sales: KSh 0")
        
        font = QFont()
        font.setPointSize(16)
        for label in [self.total_products_label, self.low_stock_label, self.todays_sales_label]:
            label.setFont(font)
        
        layout.addWidget(self.total_products_label)
        layout.addWidget(self.low_stock_label)
        layout.addWidget(self.todays_sales_label)
        layout.addStretch()
        
        self.update_metrics()

    def update_metrics(self):
        # Total Products
        products = self.db_manager.get_all_products()
        self.total_products_label.setText(f"Total Products: {len(products)}")
        
        # Low Stock
        low_stock_items = self.db_manager.get_low_stock_products()
        self.low_stock_label.setText(f"Low Stock Items: {len(low_stock_items)}")
        
        # Today's Sales
        today_sales = self.db_manager.get_sales_summary(QDate.currentDate(), QDate.currentDate())
        total_sales = sum(sale[1] for sale in today_sales)
        self.todays_sales_label.setText(f"Today's Sales: KSh {total_sales:,.2f}")


class InventoryPage(QWidget):
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Inventory Management"))

        # Buttons
        btn_layout = QHBoxLayout()
        self.add_btn = QPushButton("Add Product")
        self.add_btn.clicked.connect(self.open_add_product_dialog)
        self.edit_btn = QPushButton("Edit Product")
        self.edit_btn.clicked.connect(self.open_edit_product_dialog)
        self.delete_btn = QPushButton("Delete Product")
        self.delete_btn.clicked.connect(self.delete_product)
        self.restock_btn = QPushButton("Restock")
        self.restock_btn.clicked.connect(self.restock_product)
        
        btn_layout.addWidget(self.add_btn)
        btn_layout.addWidget(self.edit_btn)
        btn_layout.addWidget(self.delete_btn)
        btn_layout.addWidget(self.restock_btn)
        btn_layout.addStretch()
        layout.addLayout(btn_layout)

        # Table
        self.table = QTableWidget()
        self.table.setColumnCount(6)
        self.table.setHorizontalHeaderLabels(["ID", "Name", "Barcode", "Price", "Cost", "Stock"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        layout.addWidget(self.table)

        self.load_products()

    def load_products(self):
        products = self.db_manager.get_all_products()
        self.table.setRowCount(0)
        for row_number, row_data in enumerate(products):
            self.table.insertRow(row_number)
            for column_number, data in enumerate(row_data):
                self.table.setItem(row_number, column_number, QTableWidgetItem(str(data)))
    
    def get_selected_product_id(self):
        current_row = self.table.currentRow()
        if current_row == -1:
            QMessageBox.warning(self, "No Selection", "Please select a product from the table.")
            return None
        return self.table.item(current_row, 0).text()

    def open_add_product_dialog(self):
        dialog = AddProductDialog(self.db_manager, self)
        if dialog.exec():
            self.load_products()

    def open_edit_product_dialog(self):
        product_id = self.get_selected_product_id()
        if not product_id:
            return
        
        # Get full product data from DB to pass to dialog
        all_products = self.db_manager.get_all_products()
        product_data = next((p for p in all_products if str(p[0]) == product_id), None)
        
        if product_data:
            dialog = AddProductDialog(self.db_manager, product_data, self)
            if dialog.exec():
                self.load_products()

    def delete_product(self):
        product_id = self.get_selected_product_id()
        if not product_id:
            return
        
        reply = QMessageBox.question(self, 'Confirm Delete', 'Are you sure you want to delete this product?',
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
        if reply == QMessageBox.Yes:
            self.db_manager.delete_product(product_id)
            self.load_products()
            
    def restock_product(self):
        product_id = self.get_selected_product_id()
        if not product_id:
            return
        
        quantity, ok = QSpinBox.getInt(self, "Restock Product", "Enter quantity to add:", 1, 1, 10000, 1)
        if ok:
            # This is a simplified restock. A more robust version would fetch current stock first.
            # For simplicity, we'll assume the logic is to add a quantity.
            # A real implementation would do: UPDATE products SET stock = stock + ? WHERE id = ?
            # Let's fetch, update, and save to show the pattern.
            all_products = self.db_manager.get_all_products()
            product_data = next((p for p in all_products if str(p[0]) == product_id), None)
            if product_data:
                new_stock = product_data[5] + quantity
                self.db_manager.update_product(product_data[0], product_data[1], product_data[2], product_data[3], product_data[4], new_stock)
                self.load_products()


class POSPage(QWidget):
    def __init__(self, db_manager, user_role):
        super().__init__()
        self.db_manager = db_manager
        self.user_role = user_role
        self.cart = [] # List of dictionaries: {'id': 1, 'name': 'Laptop', 'price': 50000, 'quantity': 1}
        self.init_ui()

    def init_ui(self):
        main_layout = QHBoxLayout(self)
        
        # Left side: Product search and list
        left_panel = QWidget()
        left_layout = QVBoxLayout(left_panel)
        
        left_layout.addWidget(QLabel("Search Product (Name or Scan Barcode)"))
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Type name or scan barcode...")
        self.search_input.returnPressed.connect(self.search_product)
        left_layout.addWidget(self.search_input)
        
        self.product_table = QTableWidget()
        self.product_table.setColumnCount(4)
        self.product_table.setHorizontalHeaderLabels(["ID", "Name", "Price", "Stock"])
        self.product_table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.product_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.product_table.doubleClicked.connect(self.add_to_cart_from_table)
        left_layout.addWidget(self.product_table)
        
        # Right side: Cart
        right_panel = QWidget()
        right_layout = QVBoxLayout(right_panel)
        
        right_layout.addWidget(QLabel("Shopping Cart"))
        self.cart_table = QTableWidget()
        self.cart_table.setColumnCount(5)
        self.cart_table.setHorizontalHeaderLabels(["ID", "Name", "Price", "Qty", "Total"])
        self.cart_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        right_layout.addWidget(self.cart_table)
        
        # Total and buttons
        total_layout = QHBoxLayout()
        self.total_label = QLabel("Total: KSh 0.00")
        

        self.total_label.setFont(QFont("Arial", 16, QFont.Bold))
        total_layout.addWidget(self.total_label)
        total_layout.addStretch()
        
        self.checkout_btn = QPushButton("Complete Sale")
        self.checkout_btn.clicked.connect(self.checkout)
        self.checkout_btn.setFont(QFont("Arial", 12, QFont.Bold))
        total_layout.addWidget(self.checkout_btn)
        
        right_layout.addLayout(total_layout)
        
        # Use splitter for resizable panels
        splitter = QSplitter(Qt.Horizontal)
        splitter.addWidget(left_panel)
        splitter.addWidget(right_panel)
        splitter.setSizes([600, 600]) # Initial sizes
        
        main_layout.addWidget(splitter)
        
        self.update_cart_display()
        self.load_all_products()

    def load_all_products(self):
        products = self.db_manager.get_all_products()
        self.product_table.setRowCount(0)
        for row_number, row_data in enumerate(products):
            self.product_table.insertRow(row_number)
            for column_number, data in enumerate(row_data):
                self.product_table.setItem(row_number, column_number, QTableWidgetItem(str(data)))

    def search_product(self):
        search_term = self.search_input.text().strip()
        if not search_term:
            self.load_all_products()
            return
            
        # Try barcode first
        product = self.db_manager.get_product_by_barcode(search_term)
        if product:
            self.add_to_cart(product)
            self.search_input.clear()
            return
            
        # Fallback to name search
        products = self.db_manager.search_product_by_name(search_term)
        self.product_table.setRowCount(0)
        for row_number, row_data in enumerate(products):
            self.product_table.insertRow(row_number)
            for column_number, data in enumerate(row_data):
                self.product_table.setItem(row_number, column_number, QTableWidgetItem(str(data)))

    def add_to_cart_from_table(self, index):
        row = index.row()
        product_id = self.product_table.item(row, 0).text()
        name = self.product_table.item(row, 1).text()
        price = float(self.product_table.item(row, 2).text())
        stock = int(self.product_table.item(row, 3).text())
        
        product = (product_id, name, price, stock)
        self.add_to_cart(product)

    def add_to_cart(self, product):
        product_id, name, price, stock = product
        if stock <= 0:
            QMessageBox.warning(self, "Out of Stock", f"Sorry, '{name}' is out of stock.")
            return

        # Check if product already in cart
        for item in self.cart:
            if item['id'] == product_id:
                if item['quantity'] < stock:
                    item['quantity'] += 1
                else:
                    QMessageBox.warning(self, "Stock Limit", f"Cannot add more of '{name}'. Only {stock} left in stock.")
                break
        else:
            self.cart.append({'id': product_id, 'name': name, 'price': price, 'quantity': 1})
            
        self.update_cart_display()
        self.search_input.clear()
        self.load_all_products() # Refresh product list to show updated stock

    def update_cart_display(self):
        self.cart_table.setRowCount(0)
        total = 0
        for item in self.cart:
            row_position = self.cart_table.rowCount()
            self.cart_table.insertRow(row_position)
            self.cart_table.setItem(row_position, 0, QTableWidgetItem(str(item['id'])))
            self.cart_table.setItem(row_position, 1, QTableWidgetItem(item['name']))
            self.cart_table.setItem(row_position, 2, QTableWidgetItem(f"{item['price']:,.2f}"))
            self.cart_table.setItem(row_position, 3, QTableWidgetItem(str(item['quantity'])))
            item_total = item['price'] * item['quantity']
            self.cart_table.setItem(row_position, 4, QTableWidgetItem(f"{item_total:,.2f}"))
            total += item_total
            
        self.total_label.setText(f"Total: KSh {total:,.2f}")

    def checkout(self):
        if not self.cart:
            QMessageBox.information(self, "Cart Empty", "Your cart is empty. Add items to checkout.")
            return

        reply = QMessageBox.question(self, 'Confirm Checkout', f'Confirm sale of total KSh {self.calculate_total():,.2f}?',
                                     QMessageBox.Yes | QMessageBox.No, QMessageBox.Yes)
        if reply == QMessageBox.Yes:
            # Prepare data for database
            cart_items_for_db = [{'product_id': item['id'], 'quantity': item['quantity'], 'price': item['price']} for item in self.cart]
            total = self.calculate_total()
            
            # Record sale in database (cashier_id is hardcoded for simplicity)
            success = self.db_manager.record_sale(cart_items_for_db, total, cashier_id=1) 
            
            if success:
                QMessageBox.information(self, "Success", "Sale completed successfully!")
                self.print_receipt()
                self.cart = []
                self.update_cart_display()
                self.load_all_products() # Refresh stock display
            else:
                QMessageBox.critical(self, "Error", "Failed to complete the sale. Please check logs.")

    def calculate_total(self):
        return sum(item['price'] * item['quantity'] for item in self.cart)

    def print_receipt(self):
        # This is a placeholder for actual receipt printing.
        # A real implementation would use a library like `python-escpos` for thermal printers.
        # For now, we'll just show a message box with the receipt details.
        
        receipt_text = "--- SHOP RECEIPT ---\n"
        receipt_text += f"Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n"
        receipt_text += "----------------------\n"
        for item in self.cart:
            receipt_text += f"{item['name']} (x{item['quantity']}) @ {item['price']:,.2f} = {item['price']*item['quantity']:,.2f}\n"
        receipt_text += "----------------------\n"
        receipt_text += f"TOTAL: KSh {self.calculate_total():,.2f}\n"
        receipt_text += "Thank you for shopping!\n"
        
        msg = QMessageBox(self)
        msg.setWindowTitle("Receipt")
        msg.setText("Sale Successful! (Receipt Preview)")
        msg.setInformativeText(receipt_text)
        msg.setStandardButtons(QMessageBox.Ok)
        msg.exec()


class ReportsPage(QWidget):
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Sales Reports"))

        # Report controls
        controls_layout = QHBoxLayout()
        controls_layout.addWidget(QLabel("Date Range:"))
        self.date_from = QDateEdit(calendarPopup=True)
        self.date_from.setDate(QDate.currentDate().addDays(-30))
        self.date_to = QDateEdit(calendarPopup=True)
        self.date_to.setDate(QDate.currentDate())
        controls_layout.addWidget(self.date_from)
        controls_layout.addWidget(QLabel("to"))
        controls_layout.addWidget(self.date_to)
        
        self.generate_btn = QPushButton("Generate Report")
        self.generate_btn.clicked.connect(self.generate_sales_report)
        controls_layout.addWidget(self.generate_btn)
        controls_layout.addStretch()
        layout.addLayout(controls_layout)
        
        # Report display
        self.report_text = QTextEdit()
        self.report_text.setReadOnly(True)
        layout.addWidget(self.report_text)

    def generate_sales_report(self):
        sales_data = self.db_manager.get_sales_summary(self.date_from.date(), self.date_to.date())
        
        report = f"--- Sales Report ---\n"
        report += f"From: {self.date_from.date().toString('yyyy-MM-dd')} To: {self.date_to.date().toString('yyyy-MM-dd')}\n"
        report += "---------------------------------\n"
        
        total_sales = 0
        if not sales_data:
            report += "No sales found in this period.\n"
        else:
            for sale in sales_data:
                timestamp, total = sale
                report += f"Date/Time: {timestamp}, Total: KSh {total:,.2f}\n"
                total_sales += total
        
        report += "---------------------------------\n"
        report += f"Grand Total: KSh {total_sales:,.2f}\n"
        
        self.report_text.setText(report)


# --- LOGIN WINDOW ---
# The first window the 
class LoginWindow(QDialog):
    def __init__(self, db_manager):
        super().__init__()
        self.db_manager = db_manager
        self.setWindowTitle("Login")
        self.setFixedSize(300, 150)
        self.init_ui()

    def init_ui(self):
        layout = QVBoxLayout(self)
        
        form_layout = QFormLayout()
        self.username_input = QLineEdit()
        self.password_input = QLineEdit()
        self.password_input.setEchoMode(QLineEdit.Password)
        
        form_layout.addRow("Username:", self.username_input)
        form_layout.addRow("Password:", self.password_input)
        
        layout.addLayout(form_layout)
        
        login_btn = QPushButton("Login")
        login_btn.clicked.connect(self.authenticate)
        layout.addWidget(login_btn)
        
    def authenticate(self):
        username = self.username_input.text()
        password = self.password_input.text()
        
        users = self.db_manager.get_users()
        for user in users:
            if user[1] == username and user[2] == password:
                # Successful login
                self.user_role = user[3]
                self.accept() # Close dialog with success
                return
        
        # Failed login
        QMessageBox.warning(self, "Login Failed", "Invalid username or password.")


# --- MAIN EXECUTION ---
if __name__ == "__main__":
    app = QApplication(sys.argv)
    
    # Create a single database manager instance
    db_manager = DatabaseManager()
    
    # Create and show the login window
    login_window = LoginWindow(db_manager)
    
    if login_window.exec() == QDialog.Accepted:
        # If login is successful, create and show the main window
        main_win = MainWindow(login_window.user_role, db_manager)
        main_win.show()
    
    # Start the application's event loop
    sys.exit(app.exec())