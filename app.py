import streamlit as st
import sqlite3
import pandas as pd
from datetime import datetime, timedelta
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

# Создаем таблицы
c.execute('''CREATE TABLE IF NOT EXISTS stocks 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT, category TEXT, current_qty REAL, min_level REAL)''')
c.execute('''CREATE TABLE IF NOT EXISTS history 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, action TEXT, item_name TEXT, qty REAL, employee_name TEXT, employee_position TEXT)''')
c.execute('''CREATE TABLE IF NOT EXISTS notifications 
             (id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, item_name TEXT, current_qty REAL, min_level REAL)''')
conn.commit()

def get_stocks():
    return pd.read_sql("SELECT * FROM stocks", conn)

def get_history():
    return pd.read_sql("SELECT * FROM history ORDER BY id DESC", conn)

def get_notifications():
    return pd.read_sql("SELECT * FROM notifications ORDER BY id DESC", conn)

# --- ВСПОМОГАТЕЛЬНАЯ ФУНКЦИЯ ДЛЯ ГЕНЕРАЦИИ PDF ---
def generate_pdf(title, df_data, columns_map):
    pdf = FPDF()
    pdf.add_page()
    pdf.add_font('Roboto', '', 'Roboto-Regular.ttf', uni=True)
    
    pdf.set_font("Roboto", size=16)
    pdf.cell(0, 10, title, ln=1, align='C')
    pdf.set_font("Roboto", size=10)
    pdf.cell(0, 10, f"Дата формирования: {datetime.now().strftime('%d.%m.%Y %H:%M')}", ln=1, align='C')
    pdf.ln(5)
    
    pdf.set_font("Roboto", size=9)
    pdf.set_fill_color(200, 220, 255)
    
    for col_name in columns_map.values():
        pdf.cell(190 / len(columns_map), 8, col_name, border=1, fill=True, align='C')
    pdf.ln()
    
    pdf.set_font("Roboto", size=8)
    for index, row in df_data.iterrows():
        for col_key in columns_map.keys():
            val = str(row[col_key])[:30]
            pdf.cell(190 / len(columns_map), 8, val, border=1, align='C')
        pdf.ln()
        
    return bytes(pdf.output())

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
                    c.execute("INSERT INTO history (date, action, item_name, qty, employee_name, employee_position) VALUES (?, 'Удаление', ?, 0, '-', '-')", 
                              (now, item_name))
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
            
            employee_name = st.text_input("Кому выдано (ФИО сотрудника)", placeholder="Например: Иванов И.И.")
            employee_position = st.selectbox("Должность", ["Менеджер", "Бухгалтер", "Программист", "Секретарь", "Директор", "Прочее"])
            
            if st.button("Выдать", type="primary"):
                curr_qty = df[df['id'] == selected_out]['current_qty'].values[0]
                item_name = df[df['id'] == selected_out]['name'].values[0]
                
                if not employee_name:
                    st.error("Укажите, кому выдается товар!")
                elif qty_out > curr_qty:
                    st.error("Недостаточно товара на складе!")
                else:
                    c.execute("UPDATE stocks SET current_qty = current_qty - ? WHERE id = ?", (qty_out, selected_out))
                    now = datetime.now().strftime("%Y-%m-%d %H:%M")
                    c.execute("INSERT INTO history (date, action, item_name, qty, employee_name, employee_position) VALUES (?, 'Расход', ?, ?, ?, ?)", 
                              (now, item_name, qty_out, employee_name, employee_position))
                    
                    new_qty = curr_qty - qty_out
                    min_lvl = df[df['id'] == selected_out]['min_level'].values[0]
                    if new_qty <= min_lvl:
                        c.execute("INSERT INTO notifications (date, item_name, current_qty, min_level) VALUES (?, ?, ?, ?)", 
                                  (now, item_name, new_qty, min_lvl))
                    
                    conn.commit()
                    st.success(f"Товар '{item_name}' выдан сотруднику {employee_name} ({employee_position}).")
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
                c.execute("INSERT INTO history (date, action, item_name, qty, employee_name, employee_position) VALUES (?, 'Приход', ?, ?, '-', '-')", (now, item_name, qty_in))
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
                    c.execute("INSERT INTO history (date, action, item_name, qty, employee_name, employee_position) VALUES (?, 'Создание', ?, ?, '-', '-')", (now, clean_name, current_qty))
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
# 10. ОТЧЕТНОСТЬ (4 типа отчетов с PDF и Excel)
# ==========================================
elif menu == "Отчетность":
    st.subheader("Формирование отчетов")
    df = get_stocks()
    hist = get_history()
    notes = get_notifications()
    
    if not df.empty or not hist.empty:
        report_type = st.selectbox(
            "Выберите тип отчета (XOR)",
            [
                "Отчет о состоянии запасов (с выгрузкой БД)",
                "Отчет за период",
                "Отчет по товару",
                "Отчет по получателю"
            ]
        )
        
        st.divider()
        
        # --- 1. ПОЛНЫЙ ОТЧЕТ (ВСЕ ТАБЛИЦЫ БД) ---
        if "Отчет о состоянии запасов" in report_type:
            st.markdown("### Отчет о состоянии запасов и структура БД")
            
            df_report = df[['name', 'category', 'current_qty', 'min_level']].copy()
            df_report['current_qty'] = df_report['current_qty'].astype(int)
            df_report['min_level'] = df_report['min_level'].astype(int)
            df_report.columns = ["Наименование", "Категория", "Остаток", "Мин. порог"]
            
            st.dataframe(df_report, use_container_width=True)
            
            col_btn1, col_btn2 = st.columns(2)
            
            # ЭКСПОРТ В EXCEL (ВСЕ 3 ТАБЛИЦЫ, БЕЗ ТОЧЕК В НАЗВАНИЯХ ЛИСТОВ)
            with col_btn1:
                output = io.BytesIO()
                with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                    df_report.to_excel(writer, sheet_name='Таблица stocks Остатки', index=False)
                    
                    if not hist.empty:
                        hist_display = hist[['date', 'action', 'item_name', 'qty', 'employee_name', 'employee_position']].copy()
                        hist_display.columns = ["Дата", "Действие", "Товар", "Кол-во", "Сотрудник", "Должность"]
                        hist_display.to_excel(writer, sheet_name='Таблица history История', index=False)
                    else:
                        pd.DataFrame(columns=["Дата", "Действие", "Товар", "Кол-во", "Сотрудник", "Должность"]).to_excel(writer, sheet_name='Таблица history История', index=False)
                    
                    if not notes.empty:
                        notes_display = notes[['date', 'item_name', 'current_qty', 'min_level']].copy()
                        notes_display.columns = ["Дата", "Товар", "Остаток", "Минимум"]
                        notes_display.to_excel(writer, sheet_name='Таблица notifications', index=False)
                    else:
                        pd.DataFrame(columns=["Дата", "Товар", "Остаток", "Минимум"]).to_excel(writer, sheet_name='Таблица notifications', index=False)
                        
                st.download_button(
                    label="Скачать полную БД (Excel, 3 листа)",
                    data=output.getvalue(),
                    file_name=f"full_database_{datetime.now().strftime('%Y-%m-%d')}.xlsx",
                    mime="application/vnd.ms-excel",
                    use_container_width=True
                )
            
            # ЭКСПОРТ В PDF (ТОЛЬКО ОСТАТКИ)
            with col_btn2:
                if st.button("Сформировать PDF (краткий отчет)", type="primary", use_container_width=True):
                    try:
                        columns_map = {"name": "Наименование", "category": "Категория", "current_qty": "Остаток", "min_level": "Мин. порог"}
                        pdf_data = generate_pdf("Отчет о состоянии запасов", df_report, columns_map)
                        st.download_button(
                            label="Скачать PDF",
                            data=pdf_data,
                            file_name=f"stock_report_{datetime.now().strftime('%Y-%m-%d')}.pdf",
                            mime="application/pdf",
                            use_container_width=True
                        )
                    except Exception as e:
                        st.error(f"Ошибка: {e}")

        # --- 2. ОТЧЕТ ЗА ПЕРИОД ---
        elif report_type == "Отчет за период":
            st.markdown("### Отчет за период")
            col1, col2 = st.columns(2)
            with col1:
                start_date = st.date_input("Начальная дата", datetime.now() - timedelta(days=30))
            with col2:
                end_date = st.date_input("Конечная дата", datetime.now())
            
            if not hist.empty:
                hist['date'] = pd.to_datetime(hist['date'])
                mask = (hist['date'].dt.date >= start_date) & (hist['date'].dt.date <= end_date)
                filtered_hist = hist.loc[mask]
                
                df_report = filtered_hist[['date', 'action', 'item_name', 'qty', 'employee_name', 'employee_position']].copy()
                df_report['qty'] = df_report['qty'].astype(int)
                df_report.columns = ["Дата", "Действие", "Товар", "Кол-во", "Получатель", "Должность"]
                
                st.dataframe(df_report, use_container_width=True)
                
                col_btn1, col_btn2 = st.columns(2)
                with col_btn1:
                    output = io.BytesIO()
                    with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                        df_report.to_excel(writer, sheet_name='Период', index=False)
                    st.download_button(
                        label="Скачать Excel",
                        data=output.getvalue(),
                        file_name=f"period_report_{start_date}_{end_date}.xlsx",
                        mime="application/vnd.ms-excel",
                        use_container_width=True
                    )
                with col_btn2:
                    if st.button("Сформировать PDF", type="primary", use_container_width=True):
                        try:
                            columns_map = {"date": "Дата", "action": "Действие", "item_name": "Товар", "qty": "Кол-во", "employee_name": "Получатель", "employee_position": "Должность"}
                            pdf_data = generate_pdf("Отчет за период", df_report, columns_map)
                            st.download_button(
                                label="Скачать PDF",
                                data=pdf_data,
                                file_name=f"period_report_{start_date}_{end_date}.pdf",
                                mime="application/pdf",
                                use_container_width=True
                            )
                        except Exception as e:
                            st.error(f"Ошибка: {e}")
            else:
                st.info("Нет операций за выбранный период.")

        # --- 3. ОТЧЕТ ПО ТОВАРУ ---
        elif report_type == "Отчет по товару":
            st.markdown("### Отчет по товару")
            item_list = df['name'].tolist()
            if item_list:
                selected_item = st.selectbox("Выберите товар", item_list)
                
                if not hist.empty:
                    item_hist = hist[hist['item_name'] == selected_item]
                    
                    df_report = item_hist[['date', 'action', 'qty', 'employee_name', 'employee_position']].copy()
                    df_report['qty'] = df_report['qty'].astype(int)
                    df_report.columns = ["Дата", "Действие", "Кол-во", "Получатель", "Должность"]
                    
                    st.dataframe(df_report, use_container_width=True)
                    
                    col_btn1, col_btn2 = st.columns(2)
                    with col_btn1:
                        output = io.BytesIO()
                        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                            df_report.to_excel(writer, sheet_name='Товар', index=False)
                        st.download_button(
                            label="Скачать Excel",
                            data=output.getvalue(),
                            file_name=f"item_report_{selected_item}.xlsx",
                            mime="application/vnd.ms-excel",
                            use_container_width=True
                        )
                    with col_btn2:
                        if st.button("Сформировать PDF", type="primary", use_container_width=True):
                            try:
                                columns_map = {"date": "Дата", "action": "Действие", "qty": "Кол-во", "employee_name": "Получатель", "employee_position": "Должность"}
                                pdf_data = generate_pdf(f"Отчет по товару: {selected_item}", df_report, columns_map)
                                st.download_button(
                                    label="Скачать PDF",
                                    data=pdf_data,
                                    file_name=f"item_report_{selected_item}.pdf",
                                    mime="application/pdf",
                                    use_container_width=True
                                )
                            except Exception as e:
                                st.error(f"Ошибка: {e}")

        # --- 4. ОТЧЕТ ПО ПОЛУЧАТЕЛЮ ---
        elif report_type == "Отчет по получателю":
            st.markdown("### Отчет по получателю")
            
            if not hist.empty:
                employees = [e for e in hist['employee_name'].unique() if e and e != '-']
                
                if employees:
                    selected_emp = st.selectbox("Выберите сотрудника", employees)
                    emp_hist = hist[hist['employee_name'] == selected_emp]
                    
                    df_report = emp_hist[['date', 'action', 'item_name', 'qty', 'employee_position']].copy()
                    df_report['qty'] = df_report['qty'].astype(int)
                    df_report.columns = ["Дата", "Действие", "Товар", "Кол-во", "Должность"]
                    
                    st.dataframe(df_report, use_container_width=True)
                    
                    col_btn1, col_btn2 = st.columns(2)
                    with col_btn1:
                        output = io.BytesIO()
                        with pd.ExcelWriter(output, engine='xlsxwriter') as writer:
                            df_report.to_excel(writer, sheet_name='Сотрудник', index=False)
                        st.download_button(
                            label="Скачать Excel",
                            data=output.getvalue(),
                            file_name=f"employee_report_{selected_emp}.xlsx",
                            mime="application/vnd.ms-excel",
                            use_container_width=True
                        )
                    with col_btn2:
                        if st.button("Сформировать PDF", type="primary", use_container_width=True):
                            try:
                                columns_map = {"date": "Дата", "action": "Действие", "item_name": "Товар", "qty": "Кол-во", "employee_position": "Должность"}
                                pdf_data = generate_pdf(f"Отчет по получателю: {selected_emp}", df_report, columns_map)
                                st.download_button(
                                    label="Скачать PDF",
                                    data=pdf_data,
                                    file_name=f"employee_report_{selected_emp}.pdf",
                                    mime="application/pdf",
                                    use_container_width=True
                                )
                            except Exception as e:
                                st.error(f"Ошибка: {e}")
                else:
                    st.info("Нет данных о выдачах сотрудникам.")
    else:
        st.info("Нет данных для формирования отчетов.")

# ==========================================
# 11. ЖУРНАЛ ОПЕРАЦИЙ
# ==========================================
elif menu == "Журнал операций":
    st.subheader("История операций")
    hist = get_history()
    if not hist.empty:
        hist_display = hist[['date', 'action', 'item_name', 'qty', 'employee_name', 'employee_position']].copy()
        hist_display['qty'] = hist_display['qty'].astype(int)
        hist_display.columns = ["Дата", "Действие", "Наименование", "Количество", "Получатель", "Должность"]
        st.dataframe(hist_display, use_container_width=True, hide_index=True)
    else:
        st.info("Операций пока не было.")

conn.close()
