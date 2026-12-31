import sqlite3

db = sqlite3.connect(r'C:\Users\mouta\AppData\Local\UniversalScraper\database\universal_scraper.db')
c = db.cursor()

c.execute("SELECT id, start_url FROM crawl_jobs LIMIT 10")
print("Crawl jobs:")
for row in c.fetchall():
    print(row)

c.execute("SELECT id, url, title, category FROM topics WHERE category IS NOT NULL LIMIT 5")
print("Topics with category:")
for row in c.fetchall():
    print(row)
