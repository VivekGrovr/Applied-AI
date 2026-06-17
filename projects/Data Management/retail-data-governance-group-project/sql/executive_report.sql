DROP TABLE IF EXISTS gbp_datasource.executive_report;

CREATE TABLE gbp_datasource.executive_report AS
SELECT 
    -- Customer & Geography Identification
    customer_code,
    state,
    city,
    region,
    regional_manager,
    
    -- Aggregated Operational Metrics (Rounded to 2 decimals)
    SUM(quantity) AS total_quantity_purchased,
    ROUND(SUM(sales), 2) AS total_sales,
    ROUND(SUM(discount), 2) AS total_discount,
    ROUND(SUM(profit), 2) AS total_profit,
    
    -- Calculated Customer Financial Metrics
   ROUND((SUM(profit) / SUM(sales)) * 100, 2) AS lifetime_profit_margin,
    
    -- Executive Volume Metrics
    COUNT(DISTINCT order_code) AS total_distinct_orders,
    
    -- Executive Average Ticket Metric (Total Sales divided by Number of Orders)
    ROUND(SUM(sales) / COUNT(DISTINCT order_code), 2) AS order_average_price,
    
    -- Product Diversity Metrics
    COUNT(DISTINCT category) AS distinct_categories_bought,
    COUNT(DISTINCT subcategory) AS distinct_subcategories_bought

FROM gbp_datasource.main_orders
GROUP BY 
    customer_code,
    state,
    city,
    region,
    regional_manager
    
ORDER BY total_sales DESC;