import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime
import io
from fpdf import FPDF

# ==========================================
# 1. НАСТРОЙКА СТРАНИЦЫ И СТИЛИ
# ==========================================
st.set_page_config(page_title="Система управления канцтоварами", layout="wide")

st.markdown("""
<style>
    h1, h2, h3 { color: #0056b3 !important; font-family: 'Segoe UI', sans-serif; }
    .stButton>button { background-color: #0056b3; color: white; border-radius: 8px; border: none; padding: 0.5rem 1rem; font-weight: 600; }
    .stButton>button:hover { background-color: #004494; color: white; }
    div[data-testid="stMetricValue"] { color: #0056b3; font-size: 2rem !important; font-weight: bold; }
    section[data-testid="stSidebar"] { background-color: #ffffff; border-right: 1px solid #e0e0e0; }
</style>
""", unsafe_allow_html=True)

st.title("Автоматизированная система управления канцтоварами")

# ==========================================
# 2. АВТОРИЗАЦИЯ И РОЛИ
# ==========================================
if 'role' not in st.session_state:
    st.session_state['role'] = None

if st.session_state['role'] is None:
    st.subheader("Вход в систему")
    login = st.text_input("Логин (admin или user)")
    password = st.text_input("Пароль", type="password")
    
    if st.button("Войти"):
        if login == "admin" and password == "admin":
            st.session_state['role'] = 'admin'
            st.rerun()
        elif login == "user" and password == "user":
            st.session_state['role'] = 'user'
            st.rerun()
        else:
            st.error("Неверный логин или пароль!")
    st.stop()

# ==========================================
# 3. ПОДКЛЮЧЕНИЕ К БАЗЕ ДАННЫХ SQLite
# ==========================================
conn = sqlite3.connect('stocks.db', check_same_thread=False)
c = conn.cursor()

# Создаем таблицы (в history добавили employee_name)
c.execute('''CREATE TABLE IF NOT EXISTS stocks 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, category TEXT, current_qty REAL, min_level REAL)''')
c.execute('''CREATE TABLE IF NOT EXISTS history 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, action TEXT, item_name TEXT, qty REAL, employee_name TEXT)''')
c.execute('''CREATE TABLE IF NOT EXISTS notifications 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, item_name TEXT, current_qty REAL, min_level REAL)''')
conn.commit()

def get_stocks():
    return pd.read_sql("SELECT * FROM stocks", conn)

def get_history():
    return pd.read_sql("SELECT * FROM history ORDER BY id DESC", conn)

def get_notifications():
    return pd.read_sql("SELECT * FROM notifications ORDER BY id DESC", conn)

# ==========================================
# 4. ГЛОБАЛЬНЫЕ УВЕДОМЛЕНИЯ
# ==========================================
df_check = get_stocks()
if not df_check.empty:
    warnings_check = df_check[df_check['current_qty'] <= df_check['min_level']]
    if not warnings_check.empty:
        st.toast(f"Внимание! {len(warnings_check)} товар(ов) заканчивается на складе!", icon="⚠️")

# ==========================================
# 5. БОКОВАЯ ПАНЕЛЬ
# ==========================================
with st.sidebar:
    st.markdown(f"### ПОЛЬЗОВАТЕЛЬ: {st.session_state['role'].upper()}")
    st.divider()
    menu = st.radio(
        "Навигация",
        ["Главное табло", "Приход и расход", "Добавление товара", "Уведомления", "Отчетность", "Журнал операций"],
        label_visibility="collapsed"
    )
    st.divider()
    if st.button("Выйти из системы"):
        st.session_state['role'] = None
        st.rerun()

# ==========================================
# 6. ГЛАВНОЕ ТАБЛО
# ==========================================
if menu == "Главное табло":
    df = get_stocks()
    st.subheader("Сводка по запасам")
    
    if not df.empty:
        warnings_count = len(df[df['current_qty'] <= df['min_level']])
        
        col1, col2, col3 = st.columns(3)
        col1.metric("Всего наименований", len(df))
        col2.metric("Общее количество", int(df['current_qty'].sum())) 
        col3.metric("Требуют пополнения", warnings_count)

        st.divider()
        st.subheader("Текущие остатки")
        
        col_search, col_filter = st.columns(2)
        with col_search:
            search_query = st.text_input("Поиск по наименованию", "")
        with col_filter:
            categories = ["Все"] + df['category'].unique().tolist()
            selected_cat = st.selectbox("Фильтр по категории", categories)
            
        df_display = df.copy()
        if search_query:
            df_display = df_display[df_display['name'].str.contains(search_query, case=False, na=False)]
        if selected_cat != "Все":
            df_display = df_display[df_display['category'] == selected_cat]
            
        df_display = df_display[['name', 'category', 'current_qty', 'min_level']].copy()
        df_display['current_qty'] = df_display['current_qty'].astype(int)
        df_display['min_level'] = df_display['min_level'].astype(int)
        df_display.columns = ["Наименование", "Категория", "Остаток", "Мин. порог"]
        
        def highlight_status(s):
            if s['Остаток'] <= s['Мин. порог']:
                return ['background-color: #ff4b4b; color: white; font-weight: bold'] * len(s)
            return [''] * len(s)
        
        st.dataframe(df_display.style.apply(highlight_status, axis=1), use_container_width=True, hide_index=True)
        
        warnings = df[df['current_qty'] <= df['min_level']]
        if not warnings.empty:
            st.divider()
            st.error("ВНИМАНИЕ! Следующие товары достигли минимального уровня:")
            for index, row in warnings.iterrows():
                clean_name = row['name'].replace('*', '').strip()
                st.markdown(f"<b>{clean_name}</b> — осталось {int(row['current_qty'])} (минимальный порог: {int(row['min_level'])})", unsafe_allow_html=True)
        else:
            st.success("Все запасы в норме. Пополнение не требуется.")

        if st.session_state['role'] == 'admin':
            with st.expander("Удалить товар со склада"):
                stock_to_delete = st.selectbox(
                    "Выберите товар для удаления", 
                    df['id'].tolist(), 
                    format_func=lambda x: f"{df[df['id']==x]['name'].values[0]}",
                    key="del_stock_select"
                )
                if st.button("Удалить выбранный товар", type="primary"):
                    item_name = df[df['id'] == stock_to_delete]['name'].values[0]
                    c.execute("DELETE FROM stocks WHERE id = ?", (stock_to_delete,))
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    c.execute("INSERT INTO history (date, action, item_name, qty, employee_name) VALUES (?, 'Удаление', ?, 0, '-')", (now, item_name))
                    conn.commit()
                    st.success(f"Товар '{item_name}' удален.")
                    st.rerun()
    else:
        st.info("Склад пуст.")

# ==========================================
# 7. ПРИХОД И РАСХОД
# ==========================================
elif menu == "Приход и расход":
    df = get_stocks()
    if not df.empty:
        col1, col2 = st.columns(2)
        
        with col1:
            st.subheader("Списать (Выдача)")
            selected_out = st.selectbox("Выберите товар", df['id'].tolist(), format_func=lambda x: f"{df[df['id']==x]['name'].values[0]} (остаток: {int(df[df['id']==x]['current_qty'].values[0])})")
            qty_out = st.number_input("Сколько выдано?", min_value=1.0, step=1.0)
            
            # НОВОЕ ПОЛЕ: Кому выдали
            employee_name = st.text_input("Кому выдано (ФИО сотрудника)", placeholder="Например: Иванов И.И.")
            
            if st.button("Выдать", type="primary"):
                curr_qty = df[df['id'] == selected_out]['current_qty'].values[0]
                item_name = df[df['id'] == selected_out]['name'].values[0]
                
                if not employee_name:
                    st.error("Укажите, кому выдается товар!")
                elif qty_out > curr_qty:
                    st.error("Недостаточно товара на складе!")
                else:
                    # Обновляем остаток
                    c.execute("UPDATE stocks SET current_qty = current_qty - ? WHERE id = ?", (qty_out, selected_out))
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    
                    # Пишем в историю с указанием сотрудника
                    c.execute("INSERT INTO history (date, action, item_name, qty, employee_name) VALUES (?, 'Расход', ?, ?, ?)", 
                              (now, item_name, qty_out, employee_name))
                    
                    # Проверка на уведомление
                    new_qty = curr_qty - qty_out
                    min_lvl = df[df['id'] == selected_out]['min_level'].values[0]
                    if new_qty <= min_lvl:
                        c.execute("INSERT INTO notifications (date, item_name, current_qty, min_level) VALUES (?, ?, ?, ?)", 
                                  (now, item_name, new_qty, min_lvl))
                    
                    conn.commit()
                    st.success(f"Товар '{item_name}' выдан сотруднику {employee_name}.")
                    st.rerun()

        with col2:
            st.subheader("Пополнить (Приход)")
            selected_in = st.selectbox("Выберите товар", df['id'].tolist(), format_func=lambda x: f"{df[df['id']==x]['name'].values[0]} (остаток: {int(df[df['id']==x]['current_qty'].values[0])})", key="in")
            
            curr_q = df[df['id'] == selected_in]['current_qty'].values[0]
            min_l = df[df['id'] == selected_in]['min_level'].values[0]
            recommended_qty = max(1, int(min_l * 2 - curr_q))
            
            st.write(f"Рекомендуется закупить: {recommended_qty} шт. (до уровня 2x минимума)")
            
            qty_in = st.number_input("Сколько добавить?", min_value=1.0, step=1.0, value=float(recommended_qty))
            
            if st.button("Пополнить", type="primary"):
                item_name = df[df['id'] == selected_in]['name'].values[0]
                c.execute("UPDATE stocks SET current_qty = current_qty + ? WHERE id = ?", (qty_in, selected_in))
                now = datetime.now().strftime("%Y-%m-%d %H:%M")
                c.execute("INSERT INTO history (date, action, item_name, qty, employee_name) VALUES (?, 'Приход', ?, ?, '-')", (now, item_name, qty_in))
                conn.commit()
                st.success("Пополнение выполнено.")
                st.rerun()

        st.divider()
        warnings_now = df[df['current_qty'] <= df['min_level']]
        if not warnings_now.empty:
            st.error("ВНИМАНИЕ! Следующие товары достигли минимального уровня:")
            for index, row in warnings_now.iterrows():
                clean_name = row['name'].replace('*', '').strip()
                st.markdown(f"<b>{clean_name}</b> — осталось {int(row['current_qty'])} (минимальный порог: {int(row['min_level'])})", unsafe_allow_html=True)

# ==========================================
# 8. ДОБАВЛЕНИЕ ТОВАРА
# ==========================================
elif menu == "Добавление товара":
    if st.session_state['role'] != 'admin':
        st.warning("Доступ запрещен. Только администратор может добавлять товары.")
    else:
        st.subheader("Добавление нового товара")
        with st.form("add_form"):
            name = st.text_input("Наименование товара")
            category = st.selectbox("Категория", ["Бумага", "Ручки и карандаши", "Папки и файлы", "Картриджи и тонеры", "Прочее"])
            current_qty = st.number_input("Начальное количество", min_value=0.0, step=1.0)
            min_level = st.number_input("Минимальный уровень", min_value=0.0, step=1.0)
            
            if st.form_submit_button("Добавить на склад"):
                if name:
                    clean_name = name.replace('*', '').strip()
                    c.execute("INSERT INTO stocks (name, category, current_qty, min_level) VALUES (?, ?, ?, ?)", 
                              (clean_name, category, current_qty, min_level))
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    c.execute("INSERT INTO history (date, action, item_name, qty, employee_name) VALUES (?, 'Создание', ?, ?, '-')", (now, clean_name, current_qty))
                    conn.commit()
                    st.success("Товар добавлен.")
                    st.rerun()

# ==========================================
# 9. УВЕДОМЛЕНИЯ
# ==========================================
elif menu == "Уведомления":
    st.subheader("Журнал уведомлений")
    notes = get_notifications()
    if notes.empty:
        st.success("Уведомлений не было.")
    else:
        notes_display = notes[['date', 'item_name', 'current_qty', 'min_level']].copy()
        notes_display['current_qty'] = notes_display['current_qty'].astype(int)
        notes_display['min_level'] = notes_display['min_level'].astype(int)
        notes_display.columns = ["Дата события", "Наименование", "Остаток", "Минимум"]
        st.dataframe(notes_display, use_container_width=True, hide_index=True)

# ==========================================
# 10. ОТЧЕТНОСТЬ (Excel и PDF)
# ==========================================
elif menu == "Отчетность":
    st.subheader("Формирование отчетов")
    df = get_stocks()
    
    if not df.empty:
        col1, col2 = st.columns(2)
        
        # --- ЭКСПОРТ В EXCEL ---
        with col1:
            st.markdown("### Экспорт в Excel")
            st.write("Выгрузка данных по остаткам, уведомлениям и истории операций.")
            
            output = io.BytesIO()
            with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                df.to_excel(writer, sheet_name='Остатки', index=False)
                if not get_notifications().empty:
                    get_notifications().to_excel(writer, sheet_name='Уведомления', index=False)
                if not get_history().empty:
                    get_history().to_excel(writer, sheet_name='История операций', index=False)
            
            processed_data = output.getvalue()
            st.download_button(
                label="Скачать отчет в Excel",
                data=processed_data,
                file_name=f"report_{datetime.now().strftime('%Y-%m-%d')}.xlsx",
                mime="application/vnd.ms-excel",
                use_container_width=True
            )

        # --- ЭКСПОРТ В PDF ---
        with col2:
            st.markdown("### Экспорт в PDF")
            st.write("Официальный бланк отчета о состоянии склада.")
            
            if st.button("Сформировать PDF", type="primary", use_container_width=True):
                try:
                    pdf = FPDF()
                    pdf.add_page()
                    pdf.add_font('Roboto', '', 'Roboto-Regular.ttf', uni=True)
                    
                    pdf.set_font("Roboto", size=16)
                    pdf.cell(0, 10, "Отчет о состоянии запасов канцтоваров", ln=1, align='C')
                    
                    pdf.set_font("Roboto", size=10)
                    pdf.cell(0, 10, f"Дата формирования: {datetime.now().strftime('%d.%m.%Y %H:%M')}", ln=1, align='C')
                    pdf.ln(10)
                    
                    pdf.set_font("Roboto", size=9)
                    pdf.set_fill_color(200, 220, 255)
                    
                    pdf.cell(60, 8, "Наименование", border=1, fill=True)
                    pdf.cell(40, 8, "Категория", border=1, fill=True)
                    pdf.cell(25, 8, "Остаток", border=1, fill=True)
                    pdf.cell(25, 8, "Мин.", border=1, fill=True, ln=True)
                    
                    pdf.set_font("Roboto", size=8)
                    for index, row in df.iterrows():
                        name = str(row['name'])[:35]
                        pdf.cell(60, 8, name, border=1)
                        pdf.cell(40, 8, str(row['category']), border=1)
                        pdf.cell(25, 8, str(int(row['current_qty'])), border=1, align='C')
                        pdf.cell(25, 8, str(int(row['min_level'])), border=1, align='C', ln=True)
                    
                    warnings = df[df['current_qty'] <= df['min_level']]
                    if not warnings.empty:
                        pdf.ln(10)
                        pdf.set_font("Roboto", size=11)
                        pdf.cell(0, 8, "ПЕРЕЧЕНЬ ПОЗИЦИЙ, ТРЕБУЮЩИХ ПОПОЛНЕНИЯ:", ln=1)
                        pdf.set_font("Roboto", size=9)
                        pdf.set_fill_color(255, 230, 230)
                        for index, row in warnings.iterrows():
                            text = f"- {row['name']}: остаток {int(row['current_qty'])} (норматив {int(row['min_level'])})"
                            pdf.cell(0, 6, text, ln=1, fill=True)
                    
                    pdf_output = bytes(pdf.output())
                    
                    st.download_button(
                        label="Скачать PDF",
                        data=pdf_output,
                        file_name=f"report_{datetime.now().strftime('%Y-%m-%d')}.pdf",
                        mime="application/pdf",
                        use_container_width=True
                    )
                    st.success("PDF успешно сформирован!")
                except Exception as e:
                    st.error(f"Ошибка при создании PDF: {e}")
    else:
        st.info("Нет данных для отчета.")

# ==========================================
# 11. ЖУРНАЛ ОПЕРАЦИЙ (Теперь с колонкой "Получатель")
# ==========================================
elif menu == "Журнал операций":
    st.subheader("История операций")
    hist = get_history()
    if not hist.empty:
        hist_display = hist[['date', 'action', 'item_name', 'qty', 'employee_name']].copy()
        hist_display['qty'] = hist_display['qty'].astype(int)
        hist_display.columns = ["Дата", "Действие", "Наименование", "Количество", "Получатель"]
        st.dataframe(hist_display, use_container_width=True, hide_index=True)
    else:
        st.info("Операций пока не было.")

conn.close()
