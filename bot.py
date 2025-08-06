import os
import logging
import sqlite3
import asyncio
import json
from datetime import datetime, timedelta
from typing import Dict, List
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
from io import BytesIO
import pandas as pd
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, CommandHandler, MessageHandler, CallbackQueryHandler, ContextTypes, filters
import calendar

# Konfigurasi logging
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Token bot dari BotFather
BOT_TOKEN = os.getenv('BOT_TOKEN', 'YOUR_BOT_TOKEN_HERE')

class FinanceDB:
    def __init__(self):
        self.init_db()
    
    def init_db(self):
        conn = sqlite3.connect('finance.db')
        cursor = conn.cursor()
        
        # Tabel users
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS users (
                user_id INTEGER PRIMARY KEY,
                username TEXT,
                first_name TEXT,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                currency TEXT DEFAULT 'IDR',
                monthly_budget REAL DEFAULT 0
            )
        ''')
        
        # Tabel transaksi
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS transactions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                type TEXT CHECK(type IN ('income', 'expense')),
                category TEXT,
                amount REAL,
                description TEXT,
                date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Tabel kategori
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                name TEXT,
                type TEXT CHECK(type IN ('income', 'expense')),
                icon TEXT,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Tabel budget
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS budgets (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                category TEXT,
                amount REAL,
                period TEXT DEFAULT 'monthly',
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        # Tabel goals (target keuangan)
        cursor.execute('''
            CREATE TABLE IF NOT EXISTS goals (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER,
                title TEXT,
                target_amount REAL,
                current_amount REAL DEFAULT 0,
                deadline DATE,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                status TEXT DEFAULT 'active',
                FOREIGN KEY (user_id) REFERENCES users (user_id)
            )
        ''')
        
        conn.commit()
        conn.close()
    
    def register_user(self, user_id: int, username: str, first_name: str):
        conn = sqlite3.connect('finance.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT OR IGNORE INTO users (user_id, username, first_name)
            VALUES (?, ?, ?)
        ''', (user_id, username, first_name))
        
        # Tambahkan kategori default
        default_categories = [
            ('Makanan & Minuman', 'expense', '🍔'),
            ('Transportasi', 'expense', '🚗'),
            ('Belanja', 'expense', '🛒'),
            ('Tagihan', 'expense', '💳'),
            ('Kesehatan', 'expense', '🏥'),
            ('Hiburan', 'expense', '🎬'),
            ('Pendidikan', 'expense', '📚'),
            ('Gaji', 'income', '💰'),
            ('Bonus', 'income', '🎁'),
            ('Investasi', 'income', '📈'),
            ('Lain-lain', 'expense', '📦'),
        ]
        
        for cat_name, cat_type, cat_icon in default_categories:
            cursor.execute('''
                INSERT OR IGNORE INTO categories (user_id, name, type, icon)
                VALUES (?, ?, ?, ?)
            ''', (user_id, cat_name, cat_type, cat_icon))
        
        conn.commit()
        conn.close()
    
    def add_transaction(self, user_id: int, trans_type: str, category: str, amount: float, description: str = ""):
        conn = sqlite3.connect('finance.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            INSERT INTO transactions (user_id, type, category, amount, description)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, trans_type, category, amount, description))
        
        conn.commit()
        conn.close()
    
    def get_transactions(self, user_id: int, limit: int = 10):
        conn = sqlite3.connect('finance.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT type, category, amount, description, date
            FROM transactions
            WHERE user_id = ?
            ORDER BY date DESC
            LIMIT ?
        ''', (user_id, limit))
        
        transactions = cursor.fetchall()
        conn.close()
        return transactions
    
    def get_balance(self, user_id: int):
        conn = sqlite3.connect('finance.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                COALESCE(SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END), 0) as income,
                COALESCE(SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END), 0) as expense
            FROM transactions
            WHERE user_id = ?
        ''', (user_id,))
        
        result = cursor.fetchone()
        conn.close()
        
        if result:
            income, expense = result
            return income - expense, income, expense
        return 0, 0, 0
    
    def get_monthly_summary(self, user_id: int, month: int = None, year: int = None):
        if month is None:
            month = datetime.now().month
        if year is None:
            year = datetime.now().year
            
        conn = sqlite3.connect('finance.db')
        cursor = conn.cursor()
        
        cursor.execute('''
            SELECT 
                category,
                SUM(CASE WHEN type = 'income' THEN amount ELSE 0 END) as income,
                SUM(CASE WHEN type = 'expense' THEN amount ELSE 0 END) as expense
            FROM transactions
            WHERE user_id = ? 
            AND strftime('%m', date) = ? 
            AND strftime('%Y', date) = ?
            GROUP BY category
        ''', (user_id, f"{month:02d}", str(year)))
        
        result = cursor.fetchall()
        conn.close()
        return result
    
    def get_categories(self, user_id: int, trans_type: str = None):
        conn = sqlite3.connect('finance.db')
        cursor = conn.cursor()
        
        if trans_type:
            cursor.execute('''
                SELECT name, icon FROM categories
                WHERE user_id = ? AND type = ?
                ORDER BY name
            ''', (user_id, trans_type))
        else:
            cursor.execute('''
                SELECT name, type, icon FROM categories
                WHERE user_id = ?
                ORDER BY type, name
            ''', (user_id,))
        
        result = cursor.fetchall()
        conn.close()
        return result

class FinanceBot:
    def __init__(self):
        self.db = FinanceDB()
        self.user_states = {}
    
    async def start(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        self.db.register_user(user.id, user.username or "", user.first_name or "")
        
        welcome_text = f"""
🏦 **Selamat Datang di Finance Manager Bot!** 

Halo {user.first_name}! 👋

Bot ini akan membantu Anda mengelola keuangan dengan mudah dan efisien.

**✨ Fitur Utama:**
💰 Catat pemasukan & pengeluaran
📊 Laporan keuangan real-time
🎯 Target & budget monitoring
📈 Analisis tren keuangan
💎 Export data ke Excel
🔔 Reminder & notifikasi

**📱 Cara Menggunakan:**
• Gunakan /menu untuk melihat semua fitur
• Ketik nominal langsung untuk catat transaksi cepat
• Gunakan tombol di bawah untuk navigasi

Mari mulai mengatur keuangan Anda! 🚀
        """
        
        keyboard = [
            [KeyboardButton("💰 Tambah Pemasukan"), KeyboardButton("💸 Tambah Pengeluaran")],
            [KeyboardButton("📊 Laporan"), KeyboardButton("🎯 Target & Budget")],
            [KeyboardButton("📈 Statistik"), KeyboardButton("⚙️ Pengaturan")],
            [KeyboardButton("❓ Bantuan")]
        ]
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        
        await update.message.reply_text(welcome_text, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def menu(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        balance, income, expense = self.db.get_balance(user_id)
        
        menu_text = f"""
🏦 **FINANCE MANAGER MENU**

💳 **Saldo Saat Ini:** Rp {balance:,.0f}
📈 **Total Pemasukan:** Rp {income:,.0f}
📉 **Total Pengeluaran:** Rp {expense:,.0f}

**📋 Menu Utama:**
        """
        
        keyboard = [
            [
                InlineKeyboardButton("💰 Pemasukan", callback_data="add_income"),
                InlineKeyboardButton("💸 Pengeluaran", callback_data="add_expense")
            ],
            [
                InlineKeyboardButton("📊 Laporan Harian", callback_data="report_daily"),
                InlineKeyboardButton("📅 Laporan Bulanan", callback_data="report_monthly")
            ],
            [
                InlineKeyboardButton("🎯 Target Keuangan", callback_data="goals"),
                InlineKeyboardButton("💼 Budget Tracking", callback_data="budget")
            ],
            [
                InlineKeyboardButton("📈 Grafik & Statistik", callback_data="statistics"),
                InlineKeyboardButton("📤 Export Data", callback_data="export")
            ],
            [
                InlineKeyboardButton("🏷️ Kelola Kategori", callback_data="categories"),
                InlineKeyboardButton("⚙️ Pengaturan", callback_data="settings")
            ],
            [InlineKeyboardButton("🔄 Refresh", callback_data="menu")]
        ]
        
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.edit_message_text(menu_text, parse_mode='Markdown', reply_markup=reply_markup)
        else:
            await update.message.reply_text(menu_text, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def handle_message(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        text = update.message.text
        
        # Handle quick commands
        if text in ["💰 Tambah Pemasukan", "💸 Tambah Pengeluaran"]:
            trans_type = "income" if "Pemasukan" in text else "expense"
            self.user_states[user_id] = {"action": f"add_{trans_type}", "step": "amount"}
            
            await update.message.reply_text(
                f"💵 **Masukkan jumlah {text.split()[1].lower()}:**\n\n"
                "Contoh: 50000 atau 50,000\n"
                "Ketik /cancel untuk membatalkan",
                parse_mode='Markdown'
            )
            return
        
        elif text == "📊 Laporan":
            await self.show_report(update, context)
            return
        
        elif text == "🎯 Target & Budget":
            await self.show_goals(update, context)
            return
        
        elif text == "📈 Statistik":
            await self.show_statistics(update, context)
            return
        
        elif text == "⚙️ Pengaturan":
            await self.show_settings(update, context)
            return
        
        elif text == "❓ Bantuan":
            await self.show_help(update, context)
            return
        
        # Handle state-based input
        if user_id in self.user_states:
            await self.handle_state_input(update, context)
        else:
            # Try to parse as amount for quick transaction
            try:
                amount = float(text.replace(',', '').replace('.', ''))
                if amount > 0:
                    self.user_states[user_id] = {"action": "quick_add", "amount": amount, "step": "type"}
                    
                    keyboard = [
                        [InlineKeyboardButton("💰 Pemasukan", callback_data="quick_income")],
                        [InlineKeyboardButton("💸 Pengeluaran", callback_data="quick_expense")],
                        [InlineKeyboardButton("❌ Batal", callback_data="cancel")]
                    ]
                    reply_markup = InlineKeyboardMarkup(keyboard)
                    
                    await update.message.reply_text(
                        f"💵 **Rp {amount:,.0f}**\n\n"
                        "Pilih jenis transaksi:",
                        parse_mode='Markdown',
                        reply_markup=reply_markup
                    )
            except ValueError:
                await update.message.reply_text(
                    "❌ Format tidak dikenali.\n\n"
                    "💡 **Tips:**\n"
                    "• Ketik nominal langsung (contoh: 50000)\n"
                    "• Gunakan /menu untuk melihat semua fitur\n"
                    "• Gunakan tombol di bawah untuk navigasi cepat"
                )
    
    async def handle_state_input(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        text = update.message.text
        state = self.user_states[user_id]
        
        if state["step"] == "amount":
            try:
                amount = float(text.replace(',', '').replace('.', ''))
                if amount <= 0:
                    raise ValueError("Amount must be positive")
                
                state["amount"] = amount
                state["step"] = "category"
                
                trans_type = state["action"].split("_")[1]
                categories = self.db.get_categories(user_id, trans_type)
                
                if not categories:
                    await update.message.reply_text("❌ Tidak ada kategori tersedia. Silakan tambah kategori terlebih dahulu.")
                    del self.user_states[user_id]
                    return
                
                keyboard = []
                for i, (cat_name, cat_icon) in enumerate(categories):
                    keyboard.append([InlineKeyboardButton(f"{cat_icon} {cat_name}", callback_data=f"cat_{i}")])
                
                keyboard.append([InlineKeyboardButton("❌ Batal", callback_data="cancel")])
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await update.message.reply_text(
                    f"💵 **Rp {amount:,.0f}**\n\n"
                    "📝 Pilih kategori:",
                    parse_mode='Markdown',
                    reply_markup=reply_markup
                )
                
            except ValueError:
                await update.message.reply_text(
                    "❌ Format angka salah!\n\n"
                    "Contoh yang benar: 50000 atau 50,000\n"
                    "Ketik /cancel untuk membatalkan"
                )
        
        elif state["step"] == "description":
            description = text if text != "/skip" else ""
            
            trans_type = state["action"].split("_")[1]
            amount = state["amount"]
            category = state["category"]
            
            self.db.add_transaction(user_id, trans_type, category, amount, description)
            
            success_icon = "💰" if trans_type == "income" else "💸"
            trans_name = "pemasukan" if trans_type == "income" else "pengeluaran"
            
            balance, _, _ = self.db.get_balance(user_id)
            
            success_text = f"""
✅ **{trans_name.title()} berhasil dicatat!**

{success_icon} **Rp {amount:,.0f}**
📂 Kategori: {category}
📝 Deskripsi: {description or "Tidak ada"}
💳 **Saldo: Rp {balance:,.0f}**

_Transaksi telah disimpan pada {datetime.now().strftime('%d/%m/%Y %H:%M')}_
            """
            
            keyboard = [
                [InlineKeyboardButton("➕ Tambah Lagi", callback_data=f"add_{trans_type}")],
                [InlineKeyboardButton("📊 Lihat Laporan", callback_data="report_daily")],
                [InlineKeyboardButton("🏠 Menu Utama", callback_data="menu")]
            ]
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            await update.message.reply_text(success_text, parse_mode='Markdown', reply_markup=reply_markup)
            
            del self.user_states[user_id]
    
    async def handle_callback(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        query = update.callback_query
        await query.answer()
        
        user_id = query.from_user.id
        data = query.data
        
        if data == "menu":
            await self.menu(update, context)
        
        elif data in ["add_income", "add_expense"]:
            trans_type = data.split("_")[1]
            self.user_states[user_id] = {"action": data, "step": "amount"}
            
            trans_name = "pemasukan" if trans_type == "income" else "pengeluaran"
            icon = "💰" if trans_type == "income" else "💸"
            
            await query.edit_message_text(
                f"{icon} **Tambah {trans_name.title()}**\n\n"
                "💵 Masukkan jumlah:\n"
                "Contoh: 50000 atau 50,000\n\n"
                "Ketik /cancel untuk membatalkan",
                parse_mode='Markdown'
            )
        
        elif data.startswith("cat_"):
            if user_id not in self.user_states:
                return
            
            cat_index = int(data.split("_")[1])
            state = self.user_states[user_id]
            trans_type = state["action"].split("_")[1]
            
            categories = self.db.get_categories(user_id, trans_type)
            if cat_index < len(categories):
                cat_name = categories[cat_index][0]
                state["category"] = cat_name
                state["step"] = "description"
                
                await query.edit_message_text(
                    f"💵 **Rp {state['amount']:,.0f}**\n"
                    f"📂 Kategori: {cat_name}\n\n"
                    "📝 Masukkan deskripsi (opsional):\n"
                    "Atau ketik /skip untuk lewati",
                    parse_mode='Markdown'
                )
        
        elif data in ["quick_income", "quick_expense"]:
            if user_id not in self.user_states:
                return
            
            trans_type = data.split("_")[1]
            amount = self.user_states[user_id]["amount"]
            
            categories = self.db.get_categories(user_id, trans_type)
            
            keyboard = []
            for i, (cat_name, cat_icon) in enumerate(categories):
                keyboard.append([InlineKeyboardButton(f"{cat_icon} {cat_name}", callback_data=f"quick_cat_{trans_type}_{i}")])
            
            keyboard.append([InlineKeyboardButton("❌ Batal", callback_data="cancel")])
            reply_markup = InlineKeyboardMarkup(keyboard)
            
            icon = "💰" if trans_type == "income" else "💸"
            
            await query.edit_message_text(
                f"{icon} **Rp {amount:,.0f}**\n\n"
                "📝 Pilih kategori:",
                parse_mode='Markdown',
                reply_markup=reply_markup
            )
        
        elif data.startswith("quick_cat_"):
            if user_id not in self.user_states:
                return
                
            parts = data.split("_")
            trans_type = parts[2]
            cat_index = int(parts[3])
            
            amount = self.user_states[user_id]["amount"]
            categories = self.db.get_categories(user_id, trans_type)
            
            if cat_index < len(categories):
                cat_name = categories[cat_index][0]
                
                self.db.add_transaction(user_id, trans_type, cat_name, amount, "")
                
                success_icon = "💰" if trans_type == "income" else "💸"
                trans_name = "pemasukan" if trans_type == "income" else "pengeluaran"
                
                balance, _, _ = self.db.get_balance(user_id)
                
                success_text = f"""
✅ **{trans_name.title()} berhasil dicatat!**

{success_icon} **Rp {amount:,.0f}**
📂 Kategori: {cat_name}
💳 **Saldo: Rp {balance:,.0f}**
                """
                
                keyboard = [
                    [InlineKeyboardButton("➕ Tambah Lagi", callback_data=f"add_{trans_type}")],
                    [InlineKeyboardButton("📊 Lihat Laporan", callback_data="report_daily")],
                    [InlineKeyboardButton("🏠 Menu Utama", callback_data="menu")]
                ]
                reply_markup = InlineKeyboardMarkup(keyboard)
                
                await query.edit_message_text(success_text, parse_mode='Markdown', reply_markup=reply_markup)
                
                del self.user_states[user_id]
        
        elif data == "report_daily":
            await self.show_daily_report(update, context)
        
        elif data == "report_monthly":
            await self.show_monthly_report(update, context)
        
        elif data == "statistics":
            await self.show_statistics(update, context)
        
        elif data == "cancel":
            if user_id in self.user_states:
                del self.user_states[user_id]
            
            await query.edit_message_text(
                "❌ **Dibatalkan**\n\n"
                "Gunakan /menu untuk kembali ke menu utama",
                parse_mode='Markdown'
            )
    
    async def show_daily_report(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        today = datetime.now().strftime('%Y-%m-%d')
        
        transactions = self.db.get_transactions(user_id, 20)
        balance, total_income, total_expense = self.db.get_balance(user_id)
        
        report_text = f"""
📊 **LAPORAN HARIAN**
📅 {datetime.now().strftime('%d %B %Y')}

💳 **Ringkasan:**
💰 Total Pemasukan: Rp {total_income:,.0f}
💸 Total Pengeluaran: Rp {total_expense:,.0f}
📈 **Saldo: Rp {balance:,.0f}**

📋 **Transaksi Terakhir:**
        """
        
        if not transactions:
            report_text += "\n_Belum ada transaksi hari ini_"
        else:
            for i, (trans_type, category, amount, desc, date) in enumerate(transactions[:10], 1):
                icon = "💰" if trans_type == "income" else "💸"
                sign = "+" if trans_type == "income" else "-"
                date_str = datetime.strptime(date, '%Y-%m-%d %H:%M:%S').strftime('%H:%M')
                
                report_text += f"\n{i}. {icon} {sign}Rp {amount:,.0f}"
                report_text += f"\n   📂 {category} • {date_str}"
                if desc:
                    report_text += f"\n   💭 {desc}"
                report_text += "\n"
        
        keyboard = [
            [InlineKeyboardButton("📅 Laporan Bulanan", callback_data="report_monthly")],
            [InlineKeyboardButton("📈 Statistik", callback_data="statistics")],
            [InlineKeyboardButton("🏠 Menu Utama", callback_data="menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.edit_message_text(report_text, parse_mode='Markdown', reply_markup=reply_markup)
        else:
            await update.message.reply_text(report_text, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def show_monthly_report(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        now = datetime.now()
        
        monthly_data = self.db.get_monthly_summary(user_id, now.month, now.year)
        
        month_name = calendar.month_name[now.month]
        
        report_text = f"""
📅 **LAPORAN BULANAN**
🗓️ {month_name} {now.year}

📊 **Ringkasan per Kategori:**
        """
        
        total_monthly_income = 0
        total_monthly_expense = 0
        
        if not monthly_data:
            report_text += "\n_Belum ada transaksi bulan ini_"
        else:
            for category, income, expense in monthly_data:
                if income > 0 or expense > 0:
                    report_text += f"\n📂 **{category}**"
                    if income > 0:
                        report_text += f"\n   💰 +Rp {income:,.0f}"
                        total_monthly_income += income
                    if expense > 0:
                        report_text += f"\n   💸 -Rp {expense:,.0f}"
                        total_monthly_expense += expense
                    report_text += "\n"
        
        monthly_balance = total_monthly_income - total_monthly_expense
        
        report_text += f"""
💰 **Total Pemasukan Bulan Ini:** Rp {total_monthly_income:,.0f}
💸 **Total Pengeluaran Bulan Ini:** Rp {total_monthly_expense:,.0f}
📈 **Selisih Bulanan:** Rp {monthly_balance:,.0f}
        """
        
        keyboard = [
            [InlineKeyboardButton("📊 Laporan Harian", callback_data="report_daily")],
            [InlineKeyboardButton("📈 Statistik", callback_data="statistics")],
            [InlineKeyboardButton("🏠 Menu Utama", callback_data="menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.edit_message_text(report_text, parse_mode='Markdown', reply_markup=reply_markup)
        else:
            await update.message.reply_text(report_text, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def show_statistics(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        stats_text = """
📈 **STATISTIK & GRAFIK**

🚧 Fitur ini sedang dalam pengembangan!

**Yang akan tersedia:**
• 📊 Grafik pendapatan vs pengeluaran
• 📈 Tren bulanan
• 🥧 Pie chart kategori
• 📋 Analisis pengeluaran
• 💡 Insight keuangan

_Coming soon!_
        """
        
        keyboard = [
            [InlineKeyboardButton("📊 Laporan Harian", callback_data="report_daily")],
            [InlineKeyboardButton("📅 Laporan Bulanan", callback_data="report_monthly")],
            [InlineKeyboardButton("🏠 Menu Utama", callback_data="menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.edit_message_text(stats_text, parse_mode='Markdown', reply_markup=reply_markup)
        else:
            await update.message.reply_text(stats_text, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def show_goals(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        goals_text = """
🎯 **TARGET & BUDGET**

🚧 Fitur ini sedang dalam pengembangan!

**Yang akan tersedia:**
• 🎯 Set target tabungan
• 💼 Budget per kategori
• 📊 Progress tracking
• 🔔 Notifikasi budget
• 💡 Rekomendasi pengeluaran

_Coming soon!_
        """
        
        keyboard = [
            [InlineKeyboardButton("📊 Laporan", callback_data="report_daily")],
            [InlineKeyboardButton("📈 Statistik", callback_data="statistics")],
            [InlineKeyboardButton("🏠 Menu Utama", callback_data="menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.edit_message_text(goals_text, parse_mode='Markdown', reply_markup=reply_markup)
        else:
            await update.message.reply_text(goals_text, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def show_settings(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        settings_text = """
⚙️ **PENGATURAN**

🚧 Fitur ini sedang dalam pengembangan!

**Yang akan tersedia:**
• 💱 Ubah mata uang
• 🔔 Pengaturan notifikasi
• 📊 Format laporan
• 🎨 Tema interface
• 📤 Export/Import data
• 🗑️ Hapus data

_Coming soon!_
        """
        
        keyboard = [
            [InlineKeyboardButton("🏠 Menu Utama", callback_data="menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.edit_message_text(settings_text, parse_mode='Markdown', reply_markup=reply_markup)
        else:
            await update.message.reply_text(settings_text, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def show_help(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        help_text = """
❓ **BANTUAN & PANDUAN**

🚀 **Cara Cepat Memulai:**
1. Ketik nominal langsung (contoh: 50000)
2. Pilih jenis transaksi (pemasukan/pengeluaran)
3. Pilih kategori
4. Selesai!

📱 **Fitur Utama:**
• **💰 Catat Transaksi:** Catat pemasukan & pengeluaran
• **📊 Laporan:** Lihat ringkasan harian & bulanan
• **📈 Statistik:** Analisis keuangan (coming soon)
• **🎯 Target:** Set budget & target tabungan (coming soon)

⚡ **Tips & Trik:**
• Gunakan tombol keyboard untuk navigasi cepat
• Ketik /menu kapan saja untuk kembali ke menu utama
• Ketik /cancel untuk membatalkan input
• Format angka: 50000 atau 50,000 (tanpa Rp)

🔧 **Commands:**
/start - Memulai bot
/menu - Menu utama
/help - Bantuan ini
/cancel - Batalkan input

📞 **Support:**
Ada masalah? Hubungi developer di @yourusername

💡 **Pro Tips:**
• Catat transaksi secara rutin untuk hasil yang akurat
• Gunakan deskripsi untuk detail tambahan
• Cek laporan bulanan untuk evaluasi keuangan

_Bot ini gratis dan selalu dalam pengembangan!_ 🚀
        """
        
        keyboard = [
            [InlineKeyboardButton("🏠 Menu Utama", callback_data="menu")]
        ]
        reply_markup = InlineKeyboardMarkup(keyboard)
        
        if update.callback_query:
            await update.callback_query.edit_message_text(help_text, parse_mode='Markdown', reply_markup=reply_markup)
        else:
            await update.message.reply_text(help_text, parse_mode='Markdown', reply_markup=reply_markup)
    
    async def cancel(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        user_id = update.effective_user.id
        if user_id in self.user_states:
            del self.user_states[user_id]
        
        await update.message.reply_text(
            "❌ **Operasi dibatalkan**\n\n"
            "Gunakan /menu untuk kembali ke menu utama",
            parse_mode='Markdown'
        )
    
    async def error_handler(self, update: Update, context: ContextTypes.DEFAULT_TYPE):
        """Handle errors"""
        logger.error(f"Update {update} caused error {context.error}")
        
        if update.effective_message:
            await update.effective_message.reply_text(
                "❌ **Terjadi kesalahan!**\n\n"
                "Silakan coba lagi atau gunakan /menu untuk kembali ke menu utama.\n\n"
                "_Jika masalah berlanjut, hubungi support._",
                parse_mode='Markdown'
            )

def main():
    """Main function to run the bot"""
    if not BOT_TOKEN or BOT_TOKEN == 'YOUR_BOT_TOKEN_HERE':
        print("❌ Error: BOT_TOKEN tidak ditemukan!")
        print("📝 Setup:")
        print("1. Buat bot baru di @BotFather")
        print("2. Copy token dan set sebagai environment variable 'BOT_TOKEN'")
        print("3. Di Render.com, tambahkan BOT_TOKEN di Environment Variables")
        return
    
    # Create bot instance
    bot = FinanceBot()
    
    # Create application
    application = Application.builder().token(BOT_TOKEN).build()
    
    # Add handlers
    application.add_handler(CommandHandler("start", bot.start))
    application.add_handler(CommandHandler("menu", bot.menu))
    application.add_handler(CommandHandler("help", bot.show_help))
    application.add_handler(CommandHandler("cancel", bot.cancel))
    
    # Callback query handler
    application.add_handler(CallbackQueryHandler(bot.handle_callback))
    
    # Message handler
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, bot.handle_message))
    
    # Error handler
    application.add_error_handler(bot.error_handler)
    
    # Start bot
    print("🚀 Finance Manager Bot starting...")
    print(f"📱 Bot Token: {BOT_TOKEN[:10]}...")
    print("✅ Bot is running! Press Ctrl+C to stop.")
    
    # Run bot
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()
