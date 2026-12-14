package com.taxplatform.app.store;

import java.time.LocalDate;

/** Erasure/retention date arithmetic. The number of years is a PARAMETER (config legal_parameters, NEEDS_VERIFICATION),
 *  never a constant here. 29 Feb + n years lands on 28 Feb when the target year is not a leap year (java.time rule). */
public final class Retention {
    private Retention() {}

    public static LocalDate earliestPurge(LocalDate base, int years) {
        if (base == null || years < 1 || years > 50) throw new StoreException(StoreException.Code.INVALID_ARGUMENT, "retention");
        return base.plusYears(years);
    }

    /** Eligible on the earliest-purge day itself, not before. */
    public static boolean purgeEligible(LocalDate base, int years, LocalDate today) {
        return !today.isBefore(earliestPurge(base, years));
    }
}
