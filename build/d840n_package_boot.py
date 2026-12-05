#!/usr/bin/env python3
"""SK-D840N WSL boot packer. Reads regular input files only. No MTD write operations on host."""
import gzip
import hashlib
import shutil
import struct
import subprocess
import zlib

PEB, PAGE = 131072, 2048
LEB = PEB - 2 * PAGE
LAYOUT_ID = 0x7fffefff

def u32(data, offset):
    return struct.unpack_from(">I", data, offset)[0]

def require(ok, message):
    if not ok:
        raise ValueError(message)

def crc(data):
    return zlib.crc32(data) ^ 0xffffffff

def read_rootfs(path, expected_hash, expected_size):
    root, tables = {}, {}
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(PEB), b""):
            require(len(block) == PEB, "Truncated eraseblock")
            ec, vid = block[:64], block[PAGE:PAGE+64]
            require(ec[:4] == b"UBI#" and vid[:4] == b"UBI!", "Invalid UBI header")
            require(crc(ec[:60]) == u32(ec, 60) and crc(vid[:60]) == u32(vid, 60), "Header CRC mismatch")
            require(u32(ec, 16) == PAGE and u32(ec, 20) == 2 * PAGE, "Unexpected NAND geometry")
            vol, lnum = u32(vid, 8), u32(vid, 12)
            payload = block[2 * PAGE:]
            if vol == 0:
                size = u32(vid, 20)
                require(vid[5] == 2 and 0 < size <= LEB and lnum not in root, "Bad rootfs volume block")
                require(crc(payload[:size]) == u32(vid, 32), "Rootfs data CRC mismatch")
                root[lnum] = payload[:size]
            elif vol == LAYOUT_ID:
                require(lnum not in tables, "Duplicate volume table")
                tables[lnum] = payload[:128 * 172]
            else:
                raise ValueError("Unexpected initialized volume ID: " + str(vol))
    require(set(tables) == {0, 1} and tables[0] == tables[1], "Volume tables differ")
    empty_entry = bytes(168) + crc(bytes(168)).to_bytes(4, "big")
    require(tables[0][344:] == empty_entry * 126, "Unexpected additional UBI volumes")
    for i, (label, typ, autoresize) in enumerate([(b"rootfs", 2, False), (b"rootfs_data", 1, True)]):
        entry = tables[0][172*i:172*(i+1)]
        name_len = int.from_bytes(entry[14:16], "big")
        require(entry[16:16+name_len] == label and entry[12] == typ, "Unexpected UBI volume")
        require(bool(entry[144] & 1) == autoresize and crc(entry[:168]) == u32(entry, 168), "Volume table flags or CRC mismatch")
    require(sorted(root) == list(range((expected_size + LEB - 1)//LEB)), "Missing rootfs LEBs")
    image = b"".join(root[i] for i in range(len(root)))
    require(len(image) == expected_size and hashlib.sha256(image).hexdigest() == expected_hash, "Reconstructed SquashFS hash mismatch")
    return image

INIT_SOURCE = r'''
#define _GNU_SOURCE
#include <errno.h>
#include <fcntl.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/ioctl.h>
#include <sys/mount.h>
#include <sys/stat.h>
#include <sys/types.h>
#include <unistd.h>
#if RAM_TEST
#include <linux/loop.h>
#else
#include <mtd/ubi-user.h>
#include <mtd/mtd-user.h>
#endif

static void stop(const char *operation)
{
    perror(operation);
    fprintf(stderr, "D840N init stopped; use reset and the TFTP rescue image.\n");
    for (;;) pause();
}
static void directory(const char *path)
{
    if (mkdir(path, 0755) && errno != EEXIST) stop(path);
}
static void mount_fs(const char *src, const char *target, const char *type,
                     unsigned long flags, const char *options)
{
    directory(target);
    if (mount(src, target, type, flags, options)) stop(target);
}
static int open_wait(const char *path, int flags)
{
    for (int i = 0; i < 150; ++i) {
        int fd = open(path, flags | O_CLOEXEC);
        if (fd >= 0) return fd;
        if (errno != ENOENT && errno != ENXIO && errno != ENODEV) stop(path);
        usleep(200000);
    }
    stop(path);
    return -1;
}
#if RAM_TEST
static void storage(void)
{
    int file = open_wait("/root.squashfs", O_RDONLY);
    int loop = open_wait("/dev/loop0", O_RDONLY);
    if (ioctl(loop, LOOP_SET_FD, file)) stop("LOOP_SET_FD");
    mount_fs("/dev/loop0", "/rom", "squashfs", MS_RDONLY, NULL);
    close(loop);
    close(file);
    mount_fs("tmpfs", "/overlay", "tmpfs", 0, "mode=0755");
}
#else
static int equals(const char *file, const char *text)
{
    char buf[128];
    FILE *f = fopen(file, "r");
    if (!f) return 0;
    int ok = fgets(buf, sizeof(buf), f) != NULL;
    fclose(f);
    buf[strcspn(ok ? buf : "", "\r\n")] = 0;
    return ok && !strcmp(buf,text);
}
static int system_mtd(void)
{
    char p[128];
    for (int retry = 0; retry < 150; ++retry) {
        for (int id = 0; id < 64; ++id) {
            snprintf(p,sizeof(p),"/sys/class/mtd/mtd%d/name",id);
            if (!equals(p,"istore-system")) continue;
            snprintf(p,sizeof(p),"/sys/class/mtd/mtd%d/size",id);
            if (!equals(p,"205520896")) { errno = EINVAL; stop("istore-system size"); }
            return id;
        }
        usleep(200000);
    }
    errno = ENODEV; stop("istore-system");
    return -1;
}
static void storage(void)
{
    int id = system_mtd();
    char path[96], num[32];
    snprintf(num,sizeof(num),"%d",id);
    if (!equals("/sys/class/ubi/ubi0/mtd_num",num)) {
        /* Do not attach a blank NAND or a stock kernel slot as UBI. */
        snprintf(path,sizeof(path),"/dev/mtd%dro",id);
        int fd = open_wait(path,O_RDONLY);
        char magic[4];
        loff_t pos = 0;
        while (pos < 205520896) {
            int bad = ioctl(fd, MEMGETBADBLOCK, &pos);
            if (bad < 0) stop("MEMGETBADBLOCK");
            if (!bad) break;
            pos += 131072;
        }
        if (pread(fd,magic,sizeof(magic),pos)!=4 || memcmp(magic,"UBI#",4)) {
            errno=EINVAL; stop("istore-system lacks installed UBI header");
        }
        close(fd);
        struct ubi_attach_req req = {0};
        req.ubi_num=0; req.mtd_num=id; req.vid_hdr_offset=2048;
        fd=open_wait("/dev/ubi_ctrl",O_RDWR);
        if (ioctl(fd,UBI_IOCATT,&req)<0) stop("UBI_IOCATT");
        close(fd);
    }
    int vol=open_wait("/dev/ubi0_0",O_RDONLY);
    if (!equals("/sys/class/ubi/ubi0/mtd_num",num) ||
        !equals("/sys/class/ubi/ubi0_0/name","rootfs") ||
        !equals("/sys/class/ubi/ubi0_1/name","rootfs_data")) {
        errno=EINVAL; stop("unexpected UBI volume layout");
    }
    if (access("/dev/ubiblock0_0",F_OK)) {
        struct ubi_blkcreate_req block={0};
        if (ioctl(vol,UBI_IOCVOLCRBLK,&block)<0 && errno!=EEXIST) stop("UBI_IOCVOLCRBLK");
    }
    close(vol);
    close(open_wait("/dev/ubiblock0_0",O_RDONLY));
    mount_fs("/dev/ubiblock0_0","/rom","squashfs",MS_RDONLY,NULL);
    mount_fs("ubi0:rootfs_data","/overlay","ubifs",0,NULL);
}
#endif
int main(void)
{
    if (getpid()!=1) { fprintf(stderr,"This program is an initramfs PID 1.\n"); return 1; }
    mount_fs("devtmpfs","/dev","devtmpfs",MS_NOSUID,"mode=0755");
    int console=open_wait("/dev/console",O_RDWR);
    for(int fd=0;fd<3;++fd) if (dup2(console,fd)<0) stop("console");
    if(console>2) close(console);
    mount_fs("proc","/proc","proc",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL);
    mount_fs("sysfs","/sys","sysfs",MS_NOSUID|MS_NODEV|MS_NOEXEC,NULL);
    fprintf(stderr,"D840N: %s bootstrap\n",RAM_TEST ? "RAM rehearsal" : "NAND");
    storage();
    directory("/overlay/upper"); directory("/overlay/work");
    mount_fs("overlay","/newroot","overlay",0,"lowerdir=/rom,upperdir=/overlay/upper,workdir=/overlay/work");
    if (access("/newroot/sbin/init",X_OK)) stop("missing /sbin/init");
    const char *mounts[]={"/rom","/overlay","/dev","/proc","/sys"};
    for(size_t i=0;i<sizeof(mounts)/sizeof(mounts[0]);++i) {
        char target[80];
        snprintf(target,sizeof(target),"/newroot%s",mounts[i]);
        mount_fs(mounts[i],target,NULL,MS_MOVE,NULL);
    }
    if(chdir("/newroot") || mount(".","/",NULL,MS_MOVE,NULL) || chroot(".") || chdir("/")) stop("switch root");
    fprintf(stderr,"D840N: overlay ready, executing /sbin/init\n");
    execl("/sbin/init","/sbin/init",(char *)NULL);
    stop("exec /sbin/init");
    return 1;
}
'''

def run(*args, **kw):
    return subprocess.run([str(a) for a in args], check=True, **kw)

def output(*args):
    return subprocess.check_output([str(a) for a in args], text=True).strip()

def hashfile(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def children(dtb, node, flag="-l"):
    return output("fdtget",flag,dtb,node).splitlines()

def numbers(dtb, node, prop):
    return [int(x,16) for x in output("fdtget","-t","x",dtb,node,prop).split()]

def fit_part(fit, role, dest):
    node_name=output("fdtget",fit,"/configurations/conf@133",role)
    node="/images/"+node_name
    idx=children(fit,"/images").index(node_name)
    run("dumpimage","-T","flat_dt","-p",idx,"-o",dest,fit,stdout=subprocess.DEVNULL)
    data=dest.read_bytes()
    nodes=children(fit,node)
    require(bool(nodes),"Missing FIT hashes: "+role)
    for sub in nodes:
        name=node+"/"+sub
        algo=output("fdtget",fit,name,"algo")
        raw=output("fdtget","-t","bx",fit,name,"value").split()
        stored=bytes(int(b,16) for b in raw)
        calc=zlib.crc32(data).to_bytes(4,"big") if algo=="crc32" else hashlib.new(algo,data).digest()
        require(calc==stored,"FIT hash mismatch: "+role)
    return node

def prepare_dts(src, dst):
    parent="/soc/spi@10d0f000/flash@0/partitions"
    layout=[("boot",0,2),("ubiconcat0",2,32),("kernel1",34,32),("others",66,6),
            ("parameter tags",72,4),("usercfg",76,8),("middleware",84,4),
            ("wlan",88,4),("ubiconcat1",92,164)]
    require(len(children(src,parent))==len(layout),"Wrong source partition count")
    parts={}
    for label,start,size in layout:
        node=parent+"/partition@"+format(start<<20,"x")
        require(output("fdtget",src,node,"label")==label and numbers(src,node,"reg")==[start<<20,size<<20]
                and "read-only" in children(src,node,"-p"),"Wrong source partition: "+label)
        parts[label]=node
    concat="/ubi-concat"
    virtual=concat+"/partitions/partition@0"
    refs=[numbers(src,parts[k],"phandle")[0] for k in ("ubiconcat0","ubiconcat1")]
    require(numbers(src,concat,"devices")==refs and numbers(src,virtual,"reg")==[0,196<<20]
            and output("fdtget",src,virtual,"label")=="ubi-probe-ro" and
            "read-only" in children(src,virtual,"-p"),"Unexpected concatenated MTD")
    shutil.copyfile(src,dst)
    for node in (parts["ubiconcat0"],parts["ubiconcat1"],virtual):
        run("fdtput","-d",dst,node,"read-only")
    run("fdtput","-t","s",dst,virtual,"label","istore-system")
    for label,node in parts.items():
        require(("read-only" in children(dst,node,"-p")) == (label not in ("ubiconcat0","ubiconcat1")),
                "Wrong output protection: "+label)
    require("read-only" not in children(dst,virtual,"-p") and
            output("fdtget",dst,virtual,"label")=="istore-system","Output DT mismatch")

def cpio_entry(stream, ino, name, mode, payload=b"", rdev=(0,0)):
    filename=name.encode()+b"\0"
    fields=[ino,mode,0,0,2 if mode==0o40755 else 1,0,len(payload),0,0,*rdev,len(filename),0]
    header=b"070701"+"".join("%08x"%n for n in fields).encode()
    stream.extend(header+filename)
    stream.extend(b"\0"*(-len(stream)%4))
    stream.extend(payload)
    stream.extend(b"\0"*(-len(stream)%4))

def make_ramdisk(work, mode, root):
    binary=work/(mode+"-init")
    run("aarch64-linux-gnu-gcc","-Os","-static","-s","-Wall","-Wextra",
        "-DRAM_TEST="+str(int(mode=="ram")),work/"early-init.c","-o",binary)
    prog=binary.read_bytes()
    require(prog[:6]==b"\x7fELF\x02\x01" and prog[18:20]==b"\xb7\0","Wrong /init arch")
    archive=bytearray()
    cpio_entry(archive,1,"dev",0o40755)
    cpio_entry(archive,2,"dev/console",0o20600,rdev=(5,1))
    cpio_entry(archive,3,"init",0o100755,prog)
    if mode=="ram":
        cpio_entry(archive,4,"root.squashfs",0o100444,root)
    cpio_entry(archive,5,"TRAILER!!!",0)
    rd=work/(mode+".cpio.gz")
    rd.write_bytes(gzip.compress(archive,compresslevel=6,mtime=0))
    return rd

def make_fit(work, rd, dt, kernel, filename):
    # Match the storage FIT verified on the board. The gzip cpio is passed on to Linux.
    parts = {"kernel": ("kernel@133", kernel, 'type="kernel"; arch="arm64"; os="linux"; compression="gzip"; load=<0x84000000>; entry=<0x84000000>;'),
             "ramdisk": ("initramfs@133", rd, 'type="ramdisk"; arch="arm64"; os="linux"; compression="none";'),
             "fdt": ("fdt@133", dt, 'type="flat_dt"; arch="arm64"; compression="none";')}
    nodes = []
    for role, (name, path, props) in parts.items():
        require(path.parent == work, "FIT component must be in the staging directory")
        nodes.append(f'{name} {{ description="{role}"; data=/incbin/("{path.name}"); {props} '
                     'hash-1 { algo="crc32"; }; hash-2 { algo="sha1"; }; };')
    config = 'configurations { default="conf@133"; conf@133 { kernel="kernel@133"; ramdisk="initramfs@133"; fdt="fdt@133"; }; };'
    (work/"boot.its").write_text('/dts-v1/; / { description="SK-D840N"; #address-cells=<1>; images { '
                                + " ".join(nodes) + " }; " + config + " };")
    run("mkimage","-f","boot.its",filename,cwd=work,stdout=subprocess.DEVNULL)
    require(0x89000000 + filename.stat().st_size < 0x91000000, "FIT exceeds tested RAM range")
    for role, (_, path, _) in parts.items():
        check = work/("verified-" + role)
        fit_part(filename,role,check)
        require(hashfile(check) == hashfile(path), "Repack mismatch: " + role)

def wrap(stock, fit, dst):
    # Preserve the board's product, tags and slot descriptors. Only accept
    # a donor whose existing FIT and header checksums follow the known format.
    data=stock.read_bytes()
    require(len(data)==32<<20,"Expected a 32 MiB original kernel1 backup")
    h=bytearray(data[:480])
    require(h[:16]==bytes.fromhex("999999994444444455555555aaaaaaaa"),"Unknown OEM magic")
    le=lambda ofs:struct.unpack_from("<I",h,ofs)[0]
    require(le(0x5c)==480 and le(0x50)==1 and le(0x10c)==1,"Unsupported OEM header")
    require(le(0x110)==zlib.crc32(h[0x14:0x110]),"OEM header CRC differs; do not guess")
    require(data[480:484]==bytes.fromhex("d00dfeed") and 8<=le(0x58)<=len(data)-480 and
            le(0x60)==zlib.crc32(data[480:480+le(0x58)]),"OEM FIT CRC differs; do not guess")
    payload=fit.read_bytes()
    total=480+((len(payload)+15)&~15)
    for off,value in [(0x54,total),(0x58,len(payload)),(0x60,zlib.crc32(payload)),(0x64,0),(0x68,total),(0x6c,0)]:
        struct.pack_into("<I",h,off,value)
    struct.pack_into("<I",h,0x110,zlib.crc32(h[0x14:0x110]))
    require(total<=(32<<20)-4*PEB,"Slot capacity exceeded")
    dst.write_bytes(h+payload+b"\xff"*(-len(payload)%16))
    check=dst.read_bytes()
    require(len(check)==total and check[480:480+len(payload)]==payload and
            struct.unpack_from("<I",check,0x110)[0]==zlib.crc32(check[0x14:0x110]),"Packed header readback failed")
