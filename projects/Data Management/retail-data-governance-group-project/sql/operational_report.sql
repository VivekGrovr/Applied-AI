DROP TABLE IF EXISTS gbp_datasource.operational_report;

CREATE TABLE gbp_datasource.operational_report AS
SELECT 
    -- Order Information
    order_code,
    order_date,
    ship_date,
    ship_mode,
    returnflag,
    
    -- Customer & Geography Details
    customer_code,
    state,
    city,
    region,
    
    -- Aggregated Operational Metrics
    SUM(quantity) AS total_quantity_shipped,
    ROUND(SUM(sales), 2) AS total_sales,
    ROUND(SUM(discount), 2) AS total_discount,
    ROUND(SUM(profit), 2) AS total_profit,
    
    -- Calculated Financial Metrics
    ROUND((SUM(profit) / SUM(sales)) * 100, 2) AS profit_margin,
    
    -- Shipping Efficiency Metric (Calculates days between dates)
    DATEDIFF(ship_date, order_date) AS days_to_ship

FROM gbp_datasource.main_orders
GROUP BY 
    order_code,
    order_date,
    ship_date,
    ship_mode,
    returnflag,
    customer_code,
    state,
    city,
    region
    
ORDER BY order_date ASC;