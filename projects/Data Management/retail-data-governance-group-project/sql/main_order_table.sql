  CREATE TABLE main_orders AS
SELECT 
    -- 1. Orders Core Transactional Data
    o.row_id,
    #o.order_id,
    o.order_code,
    o.returnflag,
    STR_TO_DATE(o.order_date, '%c/%e/%Y') AS order_date,
    STR_TO_DATE(o.ship_date, '%c/%e/%Y') AS ship_date,
    o.sales,
    o.quantity,
    o.discount,
    o.profit,
    
    -- 2. Shipping Table Details
    sh.ship_mode,
    
    -- 3. Customer & Segment Details
    c.customer_code,
    c.customer_name,
    s.segment,
    
    -- 4. Geographic & Regional Management Hierarchy
    p.postalcode,
    ci.city,
    st.state,
    r.region,
    m.regional_manager,
    co.country_region AS country,
    
    -- 5. Product Hierarchy (Product -> Subcategory -> Category)
    pr.product_code,
    pr.product_name,
    sub.subcategory,
    cat.category

FROM 
    orders o

-- 1. Connect Shipping table
LEFT JOIN ship_mode sh 
    ON o.ship_id = sh.ship_id

-- 2. Connect Customer and Segment tables
LEFT JOIN customer c 
    ON o.customer_id = c.customer_id
LEFT JOIN segment s 
    ON c.segment_id = s.segment_id

-- 3. Connect Location & Regional Hierarchy
LEFT JOIN postalcode p 
    ON o.postal_code_id = p.postal_code_id
LEFT JOIN city ci 
    ON p.city_id = ci.city_id
LEFT JOIN state st 
    ON ci.state_id = st.state_id
LEFT JOIN region r 
    ON st.region_id = r.region_id
LEFT JOIN manager m 
    ON st.region_id = m.region_id
LEFT JOIN country co 
    ON st.country_id = co.country_id

-- 4. Connect Product Catalog & Categories
LEFT JOIN products pr 
    ON o.product_id = pr.product_id
LEFT JOIN subcategory sub 
    ON pr.subcategory_id = sub.subcategory_id
LEFT JOIN category cat 
    ON sub.category_id = cat.category_id;