-- 1. Connect Customer to Segment
ALTER TABLE customer 
ADD CONSTRAINT fk_customer_segment 
FOREIGN KEY (segment_id) REFERENCES segment(segment_id);

-- 2. Connect Location Hierarchy & Regional Hierarchy
-- Connect State to Country
ALTER TABLE state 
ADD CONSTRAINT fk_state_country 
FOREIGN KEY (country_id) REFERENCES country(country_id);

-- NEW: Connect State to Region
ALTER TABLE state 
ADD CONSTRAINT fk_state_region 
FOREIGN KEY (region_id) REFERENCES region(region_id);

-- Connect City to State
ALTER TABLE city 
ADD CONSTRAINT fk_city_state 
FOREIGN KEY (state_id) REFERENCES state(state_id);

-- Connect PostalCode to City
ALTER TABLE postalcode 
ADD CONSTRAINT fk_postalcode_city 
FOREIGN KEY (city_id) REFERENCES city(city_id);

-- 3. Connect Regional Manager to Region
ALTER TABLE manager 
ADD CONSTRAINT fk_manager_region 
FOREIGN KEY (region_id) REFERENCES region(region_id);

-- 4. Connect Product Hierarchy (Category -> Subcategory -> Products)
ALTER TABLE subcategory 
ADD CONSTRAINT fk_subcategory_category 
FOREIGN KEY (category_id) REFERENCES category(category_id);

ALTER TABLE products 
ADD CONSTRAINT fk_products_subcategory 
FOREIGN KEY (subcategory_id) REFERENCES subcategory(subcategory_id);

-- 5. Connect all main links directly to the Orders table
ALTER TABLE orders 
ADD CONSTRAINT fk_orders_shipping 
FOREIGN KEY (ship_id) REFERENCES ship_mode(ship_id),
ADD CONSTRAINT fk_orders_customer 
FOREIGN KEY (customer_id) REFERENCES customer(customer_id),
ADD CONSTRAINT fk_orders_postalcode 
FOREIGN KEY (postal_code_id) REFERENCES postalcode(postal_code_id),
ADD CONSTRAINT fk_orders_products 
FOREIGN KEY (product_id) REFERENCES products(product_id);