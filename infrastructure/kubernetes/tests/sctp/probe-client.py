import socket, sys
name, port, proto = sys.argv[1], int(sys.argv[2]), sys.argv[3]
s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM if proto == 'udp' else socket.SOCK_STREAM, socket.IPPROTO_SCTP if proto == 'sctp' else 0)
s.settimeout(5)
s.connect((name, port))
s.sendall(b'ric-sctp-probe')
if s.recv(1024) != b'ric-sctp-probe':
    raise RuntimeError('Incorrect echo response')
s.close()
print('PASS', name, port, proto)
