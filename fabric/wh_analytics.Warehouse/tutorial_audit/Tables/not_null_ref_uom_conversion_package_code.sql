CREATE TABLE [tutorial_audit].[not_null_ref_uom_conversion_package_code] (
    [package_code]     VARCHAR (20)    NULL,
    [description]      VARCHAR (60)    NULL,
    [unit_type]        VARCHAR (10)    NULL,
    [gallons]          DECIMAL (12, 6) NULL,
    [barrels]          DECIMAL (12, 6) NULL,
    [case_equivalents] DECIMAL (12, 4) NULL
);


GO