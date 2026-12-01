CREATE TABLE [audit].[not_null_stg_prod__ingredient_usage_batch_id] (
    [batch_id]        VARCHAR (20)    NULL,
    [ingredient]      VARCHAR (60)    NULL,
    [quantity]        DECIMAL (18, 4) NULL,
    [uom]             VARCHAR (10)    NULL,
    [ingredient_cost] DECIMAL (18, 2) NULL,
    [lot_no]          VARCHAR (20)    NULL,
    [recorded_at]     DATETIME2 (6)   NULL,
    [_source_file]    VARCHAR (8000)  NULL,
    [_ingested_at]    DATETIME2 (6)   NULL
);


GO