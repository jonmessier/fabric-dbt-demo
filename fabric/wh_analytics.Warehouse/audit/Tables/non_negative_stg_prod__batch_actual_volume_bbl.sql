CREATE TABLE [audit].[non_negative_stg_prod__batch_actual_volume_bbl] (
    [batch_id]           VARCHAR (20)   NULL,
    [brand_code]         VARCHAR (10)   NULL,
    [recipe_version]     VARCHAR (10)   NULL,
    [brew_date]          DATE           NULL,
    [tank_id]            VARCHAR (10)   NULL,
    [planned_volume_bbl] DECIMAL (9, 2) NULL,
    [actual_volume_bbl]  DECIMAL (9, 2) NULL,
    [batch_status]       VARCHAR (20)   NULL,
    [package_date]       DATE           NULL,
    [brewer]             VARCHAR (60)   NULL,
    [updated_at]         DATETIME2 (6)  NULL,
    [_source_file]       VARCHAR (8000) NULL,
    [_ingested_at]       DATETIME2 (6)  NULL
);


GO