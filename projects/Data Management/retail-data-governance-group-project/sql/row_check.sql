SELECT 'orders' AS table_name, COUNT(*) AS total_rows FROM gbp_datasource1.orders
UNION ALL
SELECT 'customer', COUNT(*) FROM gbp_datasource1.customer
UNION ALL
SELECT 'products', COUNT(*) FROM gbp_datasource1.products
UNION ALL
SELECT 'category', COUNT(*) FROM gbp_datasource1.category
UNION ALL
SELECT 'subcategory', COUNT(*) FROM gbp_datasource1.subcategory
UNION ALL
SELECT 'city', COUNT(*) FROM gbp_datasource1.city
UNION ALL
SELECT 'state', COUNT(*) FROM gbp_datasource1.state
UNION ALL
SELECT 'postalcode', COUNT(*) FROM gbp_datasource1.postalcode
UNION ALL
SELECT 'country', COUNT(*) FROM gbp_datasource1.country
UNION ALL
SELECT 'region', COUNT(*) FROM gbp_datasource1.region
UNION ALL
SELECT 'manager', COUNT(*) FROM gbp_datasource1.manager
UNION ALL
SELECT 'ship_mode', COUNT(*) FROM gbp_datasource1.ship_mode
UNION ALL
SELECT 'segment', COUNT(*) FROM gbp_datasource1.segment;