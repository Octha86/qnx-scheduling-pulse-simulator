/*
 * qnx-reference.c — how the simulator scenarios are written against the
 * real QNX Neutrino API (QNX 8.0). Reference/reading material for the
 * codelab; build on a QNX target or QEMU image with qcc, e.g.:
 *   qcc -Vgcc_ntoaarch64le -o qnx-reference qnx-reference.c
 * Not compiled by this repo's host-side tests.
 */
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stdio.h>
#include <sys/neutrino.h>
#include <time.h>
#include <unistd.h>

#define PULSE_CODE_TIMER (_PULSE_CODE_MINAVAIL + 1)

/* Lesson 1: per-thread policy + priority (SCHED_FIFO / SCHED_RR). */
static void set_thread_sched(pthread_t tid, int policy, int priority) {
    struct sched_param param = { .sched_priority = priority };
    pthread_setschedparam(tid, policy, &param);
}

/* Lesson 2: mutex priority inheritance is the QNX default protocol. */
static pthread_mutex_t bus_mutex;
static void init_bus_mutex(void) {
    pthread_mutexattr_t attr;
    pthread_mutexattr_init(&attr);
    pthread_mutexattr_setprotocol(&attr, PTHREAD_PRIO_INHERIT);
    pthread_mutex_init(&bus_mutex, &attr);
}

/* Lesson 3: a timer delivering pulses to a channel; the server thread
 * blocks in MsgReceive and wakes at the pulse's priority. */
static void *controller_thread(void *arg) {
    int chid = *(int *)arg;
    struct _pulse pulse;
    for (;;) {
        int rcvid = MsgReceive(chid, &pulse, sizeof(pulse), NULL);
        if (rcvid == 0 && pulse.code == PULSE_CODE_TIMER) {
            printf("timer pulse, value=%d\n", pulse.value.sival_int);
            /* handle the tick here */
        } else if (rcvid > 0) {
            MsgReply(rcvid, EOK, NULL, 0); /* Lesson 4: server inherits
                                              the client's priority until
                                              this reply */
        }
    }
    return NULL;
}

static int start_pulse_timer(int chid, int pulse_priority) {
    int coid = ConnectAttach(0, 0, chid, _NTO_SIDE_CHANNEL, 0);
    struct sigevent event;
    SIGEV_PULSE_INIT(&event, coid, pulse_priority, PULSE_CODE_TIMER, 0);
    timer_t timerid;
    timer_create(CLOCK_REALTIME, &event, &timerid);
    struct itimerspec spec = { .it_value = {0, 10000000},
                               .it_interval = {0, 10000000} }; /* 10 ms */
    return timer_settime(timerid, 0, &spec, NULL);
}

/* Lesson 4: sporadic scheduling — budget at high priority, then drop. */
static void set_sporadic(pthread_t tid) {
    struct sched_param param = {0};
    param.sched_priority = 30;
    param.sched_ss_low_priority = 5;
    param.sched_ss_repl_period = (struct timespec){0, 16000000};
    param.sched_ss_init_budget = (struct timespec){0, 4000000};
    param.sched_ss_max_repl = 4;
    pthread_setschedparam(tid, SCHED_SPORADIC, &param);
}

int main(void) {
    init_bus_mutex();
    int chid = ChannelCreate(0);
    pthread_t controller;
    pthread_create(&controller, NULL, controller_thread, &chid);
    set_thread_sched(controller, SCHED_FIFO, 15);
    set_sporadic(pthread_self());
    start_pulse_timer(chid, 35);
    pause();
    return 0;
}
