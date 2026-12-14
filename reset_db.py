import os
if os.path.exists("stocks.db"):
    os.remove("stocks.db")
    print("База данных успешно удалена!")
else:
    print("Файл базы данных не найден.")
