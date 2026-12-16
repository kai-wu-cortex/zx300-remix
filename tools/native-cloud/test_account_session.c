/* SPDX-License-Identifier: MIT */
#include <assert.h>
#include "account_session.h"

static bool saved(const char *contents)
{
    FILE *fp=tmpfile();
    assert(fp && fputs(contents,fp)>=0);
    rewind(fp);
    bool found=account_cookie_present(fp);
    fclose(fp);
    return found;
}

int main(void)
{
    assert(!saved("# Netscape HTTP Cookie File\n# MUSIC_U\n"));
    assert(!saved(".music.163.com\tTRUE\t/\tTRUE\t0\tother\tMUSIC_U\n"));
    assert(!saved(".music.163.com\tTRUE\t/\tTRUE\t0\tMUSIC_U\t\r\n"));
    assert(!saved(".music.163.com\tTRUE\t/\tTRUE\t0\tMUSIC_U_extra\tfixture\n"));
    assert(saved("#HttpOnly_.music.163.com\tTRUE\t/\tTRUE\t0\tMUSIC_U\tfixture\n"));
    assert(saved("# ordinary header\r\nmusic.163.com\tFALSE\t/\tTRUE\t0\tMUSIC_U\ttest"));
    struct account_session state={.saved=true};
    account_result(&state,"daily",false,"","error=collection_request_failed\n");
    assert(state.saved && !state.expired);
    account_result(&state,"daily",false,"","error=account_unavailable\n");
    assert(state.saved && !state.expired);
    account_result(&state,"daily",false,"","error=login_required\n");
    assert(state.saved && state.expired);
    account_result(&state,"account",true,"account\t1\tfixture\n","");
    assert(state.saved && !state.expired);
    account_result(&state,"account",false,"","error=account_unavailable");
    assert(state.saved && !state.expired);
    account_result(&state,"account",false,"","error=login_required\n");
    assert(state.expired);
    account_result(&state,"login-poll",true,"login\t801\n","");
    assert(state.expired);
    account_result(&state,"login-poll",true,"login\t803\n","");
    assert(state.saved && !state.expired);
    account_result(&state,"logout",false,"","failure");
    assert(state.saved);
    account_result(&state,"logout",true,"","");
    assert(!state.saved && !state.expired);
    account_result(&state,"daily",false,"","error=login_required\n");
    assert(!state.saved && !state.expired);
    account_result(&state,"account",true,"login\t8821\n","");
    assert(!state.saved && !state.expired);
    account_result(&state,"account",true,"account\t1\tfixture\n","");
    assert(state.saved && !state.expired);
    return 0;
}
