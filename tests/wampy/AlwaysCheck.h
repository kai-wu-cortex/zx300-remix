
#include <cstdio>
#include <cstdlib>
#include <cstring>
static void checked(bool ok,const char *expression,int line) {
 if(ok)return;
 std::fprintf(stderr,"CHECK_FAILED line=%d expression=%s\n",line,expression);
 std::fflush(stderr);
 std::exit(90);
}
#define CHECK(x) checked(bool(x),#x,__LINE__)
static void checkCanary(int argc,char **argv) {
 if(argc==2 && std::strcmp(argv[1],"--fail-check")==0) CHECK(false);
 CHECK(argc==1);
}
