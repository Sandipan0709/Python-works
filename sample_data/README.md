# Sample Datasets

This folder contains ready-to-use sample datasets for testing the analytics dashboard.

## ecommerce_sales_2023.csv

**Rows:** ~1,818  
**Columns:** 10

| Column | Type | Description |
|---|---|---|
| order_id | string | Unique order identifier |
| order_date | date (YYYY-MM-DD) | Order date |
| customer_id | string | Customer identifier |
| product_name | string | Product name |
| category | string | Product category |
| region | string | Sales region |
| quantity | integer | Units ordered |
| unit_price | float | Price per unit |
| revenue | float | Total revenue (qty × price) |
| discount_pct | float | Discount percentage applied |

**Column role mapping for best results:**
- `order_date` → Date
- `revenue` → Revenue
- `category` → Category
- `product_name` → Product
- `customer_id` → Customer
- `region` → Region
- `quantity` → Quantity

**Intentional data quality issues (for demonstration):**
- ~3% missing `revenue` values
- ~1% duplicate rows

## How to Use

1. Log into the dashboard
2. Click **Upload Dataset**
3. Upload `ecommerce_sales_2023.csv`
4. Click **Run Analytics**
5. View interactive charts, insights, and data quality report
