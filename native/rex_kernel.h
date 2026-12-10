#ifndef GORITH_REX_KERNEL_H
#define GORITH_REX_KERNEL_H

#include <stdint.h>

#define REX_KERNEL_ABI_VERSION 2
#define REX_KERNEL_WIRE_FORMAT_VERSION 2
#define REX_KERNEL_MAX_AXES 64
#define REX_KERNEL_MAX_STEPS 64
#define REX_KERNEL_MAX_PATH 32
#define REX_KERNEL_MAX_RULES 14
#define REX_KERNEL_MAX_EXPRESSION_NODES 1000000
#define REX_KERNEL_MAX_APPLICATIONS INT32_MAX
#define REX_KERNEL_MAX_PRICE_DECIMALS 9
#define REX_KERNEL_MAX_EXPANSIONS INT64_C(9007199254740991)  /* JavaScript-safe JSON integer */
#define REX_KERNEL_INTEGER_WIDTH_BITS 64

#ifdef __cplusplus
extern "C" {
#endif

/*
 * Version-2 native result structure. The Python ctypes declaration must remain
 * layout-compatible; changing field order, width, or array dimensions requires
 * an ABI version change.
 */
typedef struct RexOutcome {
    int32_t status;       /* 0 ok; 1 overflow; 2 invalid; 3 unsupported size */
    int32_t stop_reason;  /* 0 complete; 1 expansion limit; 2 application limit */
    int64_t expanded;
    int64_t generated;
    int64_t baseline_total;
    int64_t best_total;
    int32_t step_count;
    int32_t step_rule[REX_KERNEL_MAX_STEPS];
    int32_t step_app[REX_KERNEL_MAX_STEPS];
    int32_t step_path_len[REX_KERNEL_MAX_STEPS];
    int32_t step_path[REX_KERNEL_MAX_STEPS][REX_KERNEL_MAX_PATH];
} RexOutcome;

int32_t rex_abi_version(void);
int32_t rex_wire_format_version(void);
int32_t rex_native_rule_count(void);
const char *rex_native_rule_id(int32_t index);
int32_t rex_max_axes(void);
int32_t rex_max_rewrites(void);
int32_t rex_max_path(void);
int32_t rex_max_expression_nodes(void);
int64_t rex_max_applications(void);
int64_t rex_max_expansions(void);
int32_t rex_max_price_decimals(void);
int32_t rex_integer_width_bits(void);

/*
 * ABI v2 arguments:
 * - prefix-encoded expression program and its exact length;
 * - explicit selected stable rule IDs in tie-break order;
 * - one scaled exact rewrite price per selected ID;
 * - primitive prices in addition/subtraction/multiplication/exact-division/power order;
 * - non-negative search limits;
 * - caller-allocated RexOutcome.
 *
 * Return code equals RexOutcome.status: 0 success, 1 arithmetic overflow,
 * 2 invalid request/internal disagreement, 3 unsupported request/size.
 */
int32_t rex_best_first(
    const int64_t *program,
    int64_t program_len,
    const char *const *selected_rule_ids,
    int32_t selected_rule_count,
    const int64_t *rewrite_prices,
    const int64_t *primitive_prices,
    int64_t max_expansions,
    int64_t max_rewrites,
    int64_t max_nodes,
    int64_t max_applications,
    RexOutcome *out);

#ifdef __cplusplus
} /* extern "C" */
#endif

#endif /* GORITH_REX_KERNEL_H */
