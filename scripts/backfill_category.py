import sqlite3

db = sqlite3.connect(r'C:\Users\mouta\AppData\Local\UniversalScraper\database\universal_scraper.db')
c = db.cursor()
c.execute("UPDATE topics SET category = 'Forum Section 508' WHERE category IS NULL AND website_id = 2")
db.commit()
print("Updated topics with category 'Forum Section 508':", db.total_changes)
