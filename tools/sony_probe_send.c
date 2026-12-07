/* SPDX-License-Identifier: MIT
 * One fixed local command, with a bounded timeout. No network listener. */
#include <sys/socket.h>
#include <sys/un.h>
#include <sys/time.h>
#include <unistd.h>
#include <string.h>
int main(void)
{
    int fd=socket(AF_UNIX, SOCK_STREAM, 0);
    struct sockaddr_un a={.sun_family=AF_UNIX};
    struct timeval timeout={3,0};
    const unsigned char command[]={8,5,16,0};
    unsigned char reply[4]; size_t got=0;
    if(fd<0) return 1;
    strcpy(a.sun_path,"/tmp/wampy.sock");
    setsockopt(fd,SOL_SOCKET,SO_RCVTIMEO,&timeout,sizeof(timeout));
    setsockopt(fd,SOL_SOCKET,SO_SNDTIMEO,&timeout,sizeof(timeout));
    if(connect(fd,(struct sockaddr *)&a,sizeof(a)) ||
       send(fd,command,sizeof(command),0)!=sizeof(command)) { close(fd); return 1; }
    while(got<sizeof(reply)) {
        ssize_t n=recv(fd,reply+got,sizeof(reply)-got,0);
        if(n<=0) {close(fd);return 1;} got+=(size_t)n;
    }
    close(fd); return memcmp(reply,command,sizeof(reply)) ? 1:0;
}
