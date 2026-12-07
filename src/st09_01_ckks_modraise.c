#include "app_support.h"
#include "layout.h"
#include "ckks_modraise_n65536.h"

static int st_case_09_01_ckks_modraise(void)
{
    int rc = app_bind_lane();
    if (rc) return app_close(rc);
    rc = app_prepare("ckks-modraise", IMAGE_LINES, WINDOW_LINES);
    if (!rc) rc = app_run(hpu_run_ckks_modraise_n65536);
    if (!rc) rc = app_check("build/imported/ckks-modraise/golden.u32.bin",
                            outputs, OUTPUT_COUNT, IMAGE_LINES);
    return app_close(app_finish("ckks-modraise", rc));
}
ST_CASE_MAIN("09_01_ckks_modraise", "CKKS N65536 ModRaise", st_case_09_01_ckks_modraise)
