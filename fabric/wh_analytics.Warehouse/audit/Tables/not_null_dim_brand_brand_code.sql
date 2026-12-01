CREATE TABLE [audit].[not_null_dim_brand_brand_code] (
    [brand_code]            VARCHAR (10)    NULL,
    [brand_name]            VARCHAR (80)    NULL,
    [style]                 VARCHAR (40)    NULL,
    [product_category]      VARCHAR (20)    NULL,
    [abv]                   DECIMAL (4, 1)  NULL,
    [standard_cost_per_bbl] DECIMAL (18, 2) NULL
);


GO