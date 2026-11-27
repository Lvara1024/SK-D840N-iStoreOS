import base64,os,pexpect,re,shlex,subprocess,time
from pathlib import Path
P=Path(__file__).resolve().parent
# No emulated network adapters or host network access. The guest creates both ends of the test links.
cmd=['-M','virt,gic-version=2','-cpu','cortex-a53','-smp','2','-m','512M','-nographic','-monitor','none','-net','none','-no-reboot','-kernel',str(P/'kernel-out/arch/arm64/boot/Image')]
vm=pexpect.spawn('qemu-system-aarch64',cmd,encoding='utf-8',codec_errors='replace',timeout=260);vm.delaybeforesend=0.03
with (P/'vm.log').open('w',buffering=1) as log:
 vm.logfile_read=log
 try:
    vm.expect([r'Please press Enter to activate this console',r'Press the \[Enter\] key',r'root@[^\r\n]*# '],timeout=210)
    vm.sendline('');vm.expect(r'root@[^\r\n]*# ',timeout=50)
    vm.sendline("stty -echo; printf 'VM_%s\\n' READY");vm.expect('VM_READY')
    vm.sendline("cat > /tmp/guest.sh <<'D840N_EOF'")
    for line in (P/'guest-check.sh').read_text().splitlines(): vm.sendline(line)
    vm.sendline('D840N_EOF')
    vm.sendline("(sh /tmp/guest.sh; echo $? >/tmp/testrc) 2>&1 | tee /tmp/result; r=$(cat /tmp/testrc); cat /tmp/test-dns.log 2>/dev/null; logread | tail -18; tail -16 /var/log/nikki/app.log; tail -16 /var/log/nikki/core.log; printf 'GUEST_RC=%s\\n' $r")
    vm.expect(r'GUEST_RC=(\d+)',timeout=490);rc=int(vm.match[1]);assert rc != 0 or 'RAM_GUEST_CHECK_PASS' in vm.before; (P/'vm.exit').write_text(str(rc));print('guest check',rc)
 finally:
    vm.close(force=True)
raise SystemExit(rc)
