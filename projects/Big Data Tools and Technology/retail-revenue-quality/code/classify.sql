-- Input: integrated, one row per original workbook line. Amounts are GBP.
WITH classified AS (
 SELECT *,
  CASE
   WHEN upper(trim(StockCode)) IN ('M','BANK CHARGES','ADJUST','ADJUST2','AMAZONFEE','CRUK','B','D') THEN 'Adjustment or fee'
   WHEN upper(trim(StockCode)) IN ('POST','DOT','C2','C3') THEN 'Delivery service'
   WHEN upper(trim(StockCode)) IN ('S','TEST001','TEST002') THEN 'Sample or test'
   WHEN upper(trim(StockCode)) LIKE 'GIFT_%' THEN 'Voucher'
   ELSE 'Assumed merchandise'
  END AS LineClass,
  CASE
   WHEN Price IS NULL OR Quantity IS NULL THEN 'Missing amount input'
   WHEN Price < 0 THEN 'Negative price'
   WHEN Price = 0 THEN 'Zero price'
   WHEN upper(Invoice) LIKE 'C%' AND Quantity < 0 THEN 'Cancellation'
   WHEN upper(Invoice) LIKE 'C%' THEN 'Cancellation sign exception'
   WHEN Quantity > 0 THEN 'Positive sale'
   WHEN Quantity < 0 THEN 'Other negative quantity'
   ELSE 'Zero quantity'
  END AS LineStatus,
  CAST(Quantity * Price AS DECIMAL(24,4)) AS RawLineValue
 FROM integrated
), measured AS (
 SELECT *,
  CASE WHEN LineClass='Assumed merchandise' AND LineStatus='Positive sale' THEN RawLineValue ELSE CAST(0 AS DECIMAL(24,4)) END AS MerchandiseGross,
  CASE WHEN LineClass='Assumed merchandise' AND LineStatus='Cancellation' THEN -RawLineValue ELSE CAST(0 AS DECIMAL(24,4)) END AS MerchandiseCancellation,
  CASE WHEN LineClass='Assumed merchandise' AND LineStatus='Other negative quantity' THEN -RawLineValue ELSE CAST(0 AS DECIMAL(24,4)) END AS MerchandiseOtherNegative
 FROM classified
)
SELECT *, MerchandiseGross-MerchandiseCancellation-MerchandiseOtherNegative AS MerchandiseNet,
 RawLineValue-(MerchandiseGross-MerchandiseCancellation-MerchandiseOtherNegative) AS ExcludedSignedValue
FROM measured
