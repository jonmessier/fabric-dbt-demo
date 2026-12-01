CREATE TABLE [tutorial_audit].[non_negative_stg_erp__item_standard_cost] (
    [item_no]          VARCHAR (20)    NULL,
    [item_description] VARCHAR (120)   NULL,
    [brand_code]       VARCHAR (10)    NULL,
    [brand_name]       VARCHAR (80)    NULL,
    [style]            VARCHAR (40)    NULL,
    [product_category] VARCHAR (20)    NULL,
    [abv]              DECIMAL (4, 1)  NULL,
    [package_code]     VARCHAR (20)    NULL,
    [base_uom]         VARCHAR (10)    NULL,
    [standard_cost]    DECIMAL (18, 2) NULL,
    [item_status]      VARCHAR (20)    NULL,
    [created_date]     DATE            NULL,
    [updated_at]       DATETIME2 (6)   NULL,
    [_source_file]     VARCHAR (8000)  NULL,
    [_ingested_at]     DATETIME2 (6)   NULL
);


GO