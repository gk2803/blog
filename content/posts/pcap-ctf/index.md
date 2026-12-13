---
title: "DNS Tunneling: Extracting a PNG from a PCAP"
date: 2025-09-17
description: "Analysing suspicious DNS traffic and reconstructing an exfiltrated PNG file from a packet capture."
tags: ["tech"]
---

This write-up documents the analysis of a packet capture (`pcap`) and the
extraction of a file transmitted through DNS queries. The analysis was
originally part of a university project.

The original repository, including the packet capture, is available
[on GitHub](https://github.com/gk2803/pcap_ctf).

### Initial approach

To read the packets.pcap, we use *tshark*, which is intended for
network data analysis and packet capture.

```bash
tshark -r packets.pcap
```

We observe that all Ethernet frames contain packets performing DNS
lookups to the address jz-n-bs.local.  In cases of data exfiltration
through *DNS*, it is standard practice to split the data into many
subdomains in order to fully exploit the maximum packet size (253
ASCII characters, with a maximum length of 64 characters per
subdomain).  This behavior is also reflected in our case.

We use  *tshark*  to isolate the requests that go *only* to the server.
```bash
tshark -r packets.pcap -T fields -e dns.qry.name -e dns.resp.name -Y "dns.flags.response == 0" >> queries
```
Our reasoning is based on the *assumption* that the server’s responses do
not affect the content of subsequent client queries.
We finally get something like this 
![Tshark-filtering](data/filtering.png)

In order to fully filter the file, we must strip every character and
string that are not part of the queried subdomains — i.e. any
character that is not a valid hexadecimal digit. Such characters, as
are newlines (`\n`), dots (`.`), tabs (`\t`) and
spaces. We must also remove the string that contains the domain name
of the C2  authoritative DNS server, which is
`jz-n-bs.local`.

```bash
cat queries | sed 's/\.jz-n-bs\.local//g' | tr -d '\n\.\ \t' >> out.hex
```

![character-deletion](data/character-deletion.png)

The final file `out.hex` has the form shown above. Next we read the
 ASCII representation of the data. If the transmitted data is not
 encrypted, we might recover a file signature (file magic number) or
 some plaintext that will help the analysis.

![hex-to-binary](data/hex-to-binary.png)

Indeed, it appears that a `PNG` file is contained in the data — which
checks out by the signature `89504e470d0a1a0a`. Notice that there are
some extra bytes before the signature which must be removed in order
to have a  valid `PNG` file. According to the `PNG` specification, the
structure that denotes the end of file is:

| chunk size | chunk type | chunk data | crc |
|---:|:---:|:---:|:---:|
| 4 bytes | 4 bytes | null | 4 bytes |
| `0x00000000` | `0x49454e44` | | `0xae426082` |

The chunk type (we abusively call it “identifier” here) translates in
ASCII to `IEND`.

![End-of-file](data/eof.png)

The structure of the identifier --as shown above-- does not have the
correct form: the four zero bytes that specify size are missing and
the first byte of the `IEND` identifier is wrong. Even though there
are hints of a `PNG` document inside the transmitted data, there seems
to be some sort of corruption in the transmitted data. 


# dnscat2
To continue the analysis we looked into the literature on tools used
for DNS tunneling. The most common are `iodine` and `dnscat2`. While
`iodine` specializes in tunneling IPv4 over DNS, `dnscat2` focuses on
creating a Command and Control (C2) channel over DNS with optional
encryption — making it a strong candidate for this attack.


The main packet types in the `dnscat2` protocol are `syn`, `fin` and
`msg`. The header of `msg` packets, which appear in the majority of
packets, is 9 bytes and contains:

| packet id | message type | session id | initial sequence number | options |
|---:|:---:|:---:|---:|---:|
| 2 bytes | 1 byte | 2 bytes | 2 bytes | 2 bytes |

Our initial approach did **not** account for this per-packet header,
which explains the corrupted data. Assuming `dnscat2` was used, we
adjust our approach by adding a step that removes the header bytes.

---

### Second approach

We again work with the `queries` file containing the unfiltered DNS
request packets, and delete the first **18 hexadecimal characters** of
each request 

> Note: the `dnscat2`
> `msg` header is 9 bytes.

Now, both the `PNG` signature and the `IEND` identifier are  valid.
```bash
cat queries | cut -c 1-18 --complement | sed 's/\.jz-n-bs\.local//g' | tr -d '\n\.\ \t' | xxd -r -p > out.bin
cat out.bin | hexdump -C | head
```

![2nd-approach](data/2nd-approach.png)

All that remains is to shift the first 8 bytes so the `PNG` signature
is at the very start of the file. We can trivially use `dd` for the job:

```bash
dd if=out.bin of=flag.png bs=1 skip=8 && open flag.png
```

Flag is finally extracted

![flag](data/flag.png)

