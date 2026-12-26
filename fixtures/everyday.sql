-- ============================================================
-- ORIGINAL SOFTWARE
--
-- Creator: Randy Vickers
-- Software Architect: Randy Vickers
-- Copyright (c) 2026 Randy Vickers
--
-- License: MIT (see the LICENSE file)
-- PlainSight is distributed under the MIT License, permitting use,
-- modification, redistribution, and commercial application, subject to
-- preservation of the original copyright and license notices.
-- ============================================================
CREATE TABLE customers (
    id INTEGER PRIMARY KEY,
    name VARCHAR(80) NOT NULL,
    joined DATE DEFAULT CURRENT_DATE
);

CREATE TABLE orders (
    id INTEGER PRIMARY KEY,
    customer_id INTEGER NOT NULL REFERENCES customers(id) ON DELETE CASCADE,
    total NUMERIC(10, 2) CHECK (total >= 0),
    paid BOOLEAN DEFAULT FALSE
);

CREATE INDEX orders_by_customer ON orders (customer_id);

INSERT INTO customers (id, name) VALUES (1, 'Ada'), (2, 'Grace');

SELECT c.name, COUNT(*) AS orders, SUM(o.total) AS spent
FROM customers c
LEFT JOIN orders o ON o.customer_id = c.id
WHERE c.joined > '2026-01-01' AND o.paid
GROUP BY c.name
HAVING SUM(o.total) > 100
ORDER BY spent DESC
LIMIT 10;

UPDATE orders SET paid = TRUE WHERE id = 7;
DELETE FROM orders WHERE paid = FALSE AND total = 0;

CREATE FUNCTION pay(p_order INTEGER) RETURNS NUMERIC AS $$
DECLARE
    v_total NUMERIC := 0;
BEGIN
    SELECT total INTO v_total FROM orders WHERE id = p_order;
    IF NOT FOUND THEN
        RAISE EXCEPTION 'no order %', p_order;
    ELSIF v_total > 1000 THEN
        PERFORM notify_owner(p_order);
    END IF;
    UPDATE orders SET paid = TRUE WHERE id = p_order;
    RETURN v_total;
END;
$$ LANGUAGE plpgsql;

CREATE FUNCTION notify_owner(p_order INTEGER) RETURNS VOID AS $$
BEGIN
    INSERT INTO notes (order_id, text) VALUES (p_order, 'big order');
END;
$$ LANGUAGE plpgsql;
