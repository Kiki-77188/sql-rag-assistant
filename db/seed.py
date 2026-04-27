"""
db/seed.py  —  生成并写入测试数据
用法: python db/seed.py
"""
import random
import datetime
from pathlib import Path
import pymysql
from dotenv import load_dotenv
import os

load_dotenv()

CITIES   = ["北京","上海","广州","深圳","杭州","成都","武汉","南京","西安","重庆"]
REGIONS  = ["华北","华东","华南","华中","西南","西北","东北"]
METHODS  = ["alipay","wechat","card","bank"]
TIERS    = ["normal","silver","gold","VIP"]
CATEGORIES = ["手机数码","服装配饰","美妆护肤","家居用品","运动户外","图书教育","食品生鲜"]
STATUSES = ["pending","completed","cancelled","refunded"]

def get_conn():
    return pymysql.connect(
        host=os.getenv("DB_HOST","localhost"),
        port=int(os.getenv("DB_PORT",3306)),
        user=os.getenv("DB_USER","root"),
        password=os.getenv("DB_PASSWORD",""),
        database=os.getenv("DB_NAME","ecommerce_db"),
        charset="utf8mb4",
    )

def seed(n_users=500, n_products=100, n_orders=2000):
    conn = get_conn()
    cur  = conn.cursor()

    print("▶ 写入供应商...")
    suppliers = [(f"供应商{i}", f"supplier{i}@example.com", random.choice(["中国","美国","日本","德国"])) for i in range(1,11)]
    cur.executemany("INSERT IGNORE INTO suppliers(name,contact_email,country) VALUES(%s,%s,%s)", suppliers)

    print("▶ 写入用户...")
    users = []
    for i in range(1, n_users+1):
        reg = datetime.date(2022,1,1) + datetime.timedelta(days=random.randint(0,900))
        users.append((f"user_{i:04d}", f"user{i}@example.com", random.choice(TIERS), reg, random.choice(CITIES)))
    cur.executemany(
        "INSERT IGNORE INTO users(username,email,tier,register_date,city) VALUES(%s,%s,%s,%s,%s)", users)

    print("▶ 写入商品...")
    products = []
    for i in range(1, n_products+1):
        products.append((
            f"{random.choice(CATEGORIES)}商品_{i:03d}",
            random.choice(CATEGORIES),
            round(random.uniform(9.9, 9999.9), 2),
            random.randint(0, 500),
            random.randint(1, 10),
        ))
    cur.executemany(
        "INSERT IGNORE INTO products(name,category,price,stock_qty,supplier_id) VALUES(%s,%s,%s,%s,%s)", products)

    print("▶ 写入订单 & 支付 & 评价...")
    cur.execute("SELECT user_id FROM users LIMIT %s", (n_users,))
    user_ids = [r[0] for r in cur.fetchall()]
    cur.execute("SELECT product_id, price FROM products LIMIT %s", (n_products,))
    prod_rows = cur.fetchall()

    for _ in range(n_orders):
        uid  = random.choice(user_ids)
        pid, price = random.choice(prod_rows)
        qty  = random.randint(1,5)
        amt  = round(price * qty, 2)
        stat = random.choices(STATUSES, weights=[5,70,15,10])[0]
        days_ago = random.randint(0, 365)
        created  = datetime.datetime.now() - datetime.timedelta(days=days_ago)

        cur.execute(
            "INSERT INTO orders(user_id,product_id,quantity,total_amount,status,region,created_at) "
            "VALUES(%s,%s,%s,%s,%s,%s,%s)",
            (uid, pid, qty, amt, stat, random.choice(REGIONS), created)
        )
        oid = cur.lastrowid

        # payment
        p_stat = "success" if stat=="completed" else ("failed" if stat=="cancelled" else "pending")
        paid_at = created + datetime.timedelta(minutes=random.randint(1,30)) if p_stat=="success" else None
        cur.execute(
            "INSERT INTO payments(order_id,method,status,amount,currency,paid_at) VALUES(%s,%s,%s,%s,%s,%s)",
            (oid, random.choice(METHODS), p_stat, amt, "CNY", paid_at)
        )

        # review (only completed orders, ~60%)
        if stat=="completed" and random.random()<0.6:
            cur.execute(
                "INSERT INTO reviews(user_id,product_id,rating,content,created_at) VALUES(%s,%s,%s,%s,%s)",
                (uid, pid, random.randint(1,5), "测试评价内容", created + datetime.timedelta(days=random.randint(1,7)))
            )

    conn.commit()
    cur.close()
    conn.close()
    print(f"✅ 数据写入完成：{n_users} 用户, {n_products} 商品, {n_orders} 订单")

if __name__ == "__main__":
    seed()
