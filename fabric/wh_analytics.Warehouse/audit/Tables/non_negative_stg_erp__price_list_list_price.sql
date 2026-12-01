CREATE TABLE [audit].[non_negative_stg_erp__price_list_list_price] (
    [item_no]       VARCHAR (20)    NULL,
    [price_tier]    VARCHAR (5)     NULL,
    [list_price]    DECIMAL (18, 2) NULL,
    [currency]      VARCHAR (3)     NULL,
    [starting_date] DATE            NULL,
    [ending_date]   DATE            NULL,
    [is_current]    BIT             NULL,
    [updated_at]    DATETIME2 (6)   NULL,
    [_source_file]  VARCHAR (8000)  NULL,
    [_ingested_at]  DATETIME2 (6)   NULL
);


GO