CREATE TABLE [audit].[not_null_dim_product_product_key] (
    [product_key]         VARCHAR (40)    NULL,
    [item_no]             VARCHAR (20)    NULL,
    [product_name]        VARCHAR (160)   NULL,
    [brand_code]          VARCHAR (10)    NULL,
    [package_code]        VARCHAR (20)    NULL,
    [package_description] VARCHAR (60)    NULL,
    [unit_type]           VARCHAR (10)    NULL,
    [barrels_per_unit]    DECIMAL (12, 6) NULL,
    [product_source]      VARCHAR (10)    NULL,
    [standard_cost]       DECIMAL (18, 2) NULL
);


GO