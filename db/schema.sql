-- ============================================================
-- 智能SQL分析助手 · 电商业务数据库 Schema
-- ============================================================

CREATE DATABASE IF NOT EXISTS ecommerce_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE ecommerce_db;

-- ── 用户表 ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS users (
    user_id       BIGINT       NOT NULL AUTO_INCREMENT COMMENT '用户ID',
    username      VARCHAR(60)  NOT NULL                COMMENT '用户名',
    email         VARCHAR(120) NOT NULL                COMMENT '邮箱',
    tier          ENUM('normal','silver','gold','VIP') NOT NULL DEFAULT 'normal' COMMENT '会员等级',
    register_date DATE         NOT NULL                COMMENT '注册日期',
    city          VARCHAR(60)  DEFAULT NULL            COMMENT '所在城市',
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (user_id),
    UNIQUE KEY uk_email (email),
    KEY idx_tier (tier),
    KEY idx_register_date (register_date)
) ENGINE=InnoDB COMMENT='用户信息表';

-- ── 供应商表 ──────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS suppliers (
    supplier_id   BIGINT       NOT NULL AUTO_INCREMENT COMMENT '供应商ID',
    name          VARCHAR(120) NOT NULL                COMMENT '供应商名称',
    contact_email VARCHAR(120) DEFAULT NULL            COMMENT '联系邮箱',
    country       VARCHAR(60)  DEFAULT NULL            COMMENT '国家',
    PRIMARY KEY (supplier_id)
) ENGINE=InnoDB COMMENT='供应商表';

-- ── 商品表 ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS products (
    product_id    BIGINT         NOT NULL AUTO_INCREMENT COMMENT '商品ID',
    name          VARCHAR(120)   NOT NULL               COMMENT '商品名称',
    category      VARCHAR(60)    NOT NULL               COMMENT '商品分类',
    price         DECIMAL(10, 2) NOT NULL               COMMENT '售价',
    stock_qty     INT            NOT NULL DEFAULT 0     COMMENT '库存数量',
    supplier_id   BIGINT         DEFAULT NULL           COMMENT '供应商ID',
    created_at    DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (product_id),
    KEY idx_category (category),
    KEY idx_supplier (supplier_id),
    KEY idx_stock (stock_qty),
    CONSTRAINT fk_product_supplier FOREIGN KEY (supplier_id) REFERENCES suppliers (supplier_id)
) ENGINE=InnoDB COMMENT='商品信息表';

-- ── 订单表 ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS orders (
    order_id      BIGINT         NOT NULL AUTO_INCREMENT COMMENT '订单ID',
    user_id       BIGINT         NOT NULL               COMMENT '用户ID',
    product_id    BIGINT         NOT NULL               COMMENT '商品ID',
    quantity      INT            NOT NULL DEFAULT 1     COMMENT '购买数量',
    total_amount  DECIMAL(12, 2) NOT NULL               COMMENT '订单总金额',
    status        VARCHAR(20)    NOT NULL DEFAULT 'pending' COMMENT '订单状态: pending/completed/cancelled/refunded',
    region        VARCHAR(50)    DEFAULT NULL           COMMENT '下单地区',
    created_at    DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at    DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    PRIMARY KEY (order_id),
    KEY idx_user (user_id),
    KEY idx_product (product_id),
    KEY idx_status (status),
    KEY idx_created_at (created_at),
    KEY idx_region (region),
    CONSTRAINT fk_order_user    FOREIGN KEY (user_id)    REFERENCES users    (user_id),
    CONSTRAINT fk_order_product FOREIGN KEY (product_id) REFERENCES products (product_id)
) ENGINE=InnoDB COMMENT='订单表';

-- ── 支付表 ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS payments (
    payment_id    BIGINT         NOT NULL AUTO_INCREMENT COMMENT '支付ID',
    order_id      BIGINT         NOT NULL               COMMENT '订单ID',
    method        VARCHAR(30)    NOT NULL               COMMENT '支付方式: alipay/wechat/card/bank',
    status        VARCHAR(20)    NOT NULL DEFAULT 'pending' COMMENT '支付状态: pending/success/failed/refunded',
    amount        DECIMAL(12, 2) NOT NULL               COMMENT '支付金额',
    currency      CHAR(3)        NOT NULL DEFAULT 'CNY' COMMENT '货币代码',
    paid_at       DATETIME       DEFAULT NULL           COMMENT '支付时间',
    created_at    DATETIME       NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (payment_id),
    KEY idx_order (order_id),
    KEY idx_method (method),
    KEY idx_status (status),
    KEY idx_paid_at (paid_at),
    CONSTRAINT fk_payment_order FOREIGN KEY (order_id) REFERENCES orders (order_id)
) ENGINE=InnoDB COMMENT='支付记录表';

-- ── 评价表 ────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS reviews (
    review_id     BIGINT       NOT NULL AUTO_INCREMENT COMMENT '评价ID',
    user_id       BIGINT       NOT NULL               COMMENT '用户ID',
    product_id    BIGINT       NOT NULL               COMMENT '商品ID',
    rating        TINYINT      NOT NULL               COMMENT '评分 1-5',
    content       TEXT         DEFAULT NULL           COMMENT '评价内容',
    created_at    DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (review_id),
    KEY idx_user (user_id),
    KEY idx_product (product_id),
    KEY idx_rating (rating),
    CONSTRAINT fk_review_user    FOREIGN KEY (user_id)    REFERENCES users    (user_id),
    CONSTRAINT fk_review_product FOREIGN KEY (product_id) REFERENCES products (product_id),
    CONSTRAINT chk_rating CHECK (rating BETWEEN 1 AND 5)
) ENGINE=InnoDB COMMENT='商品评价表';
