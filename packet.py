import struct

#packet format defines the size of each packet and the data type of each piece of the packet
#20-byte binary packet: Sequence# -> Timestamp -> Temperature -> Humidity -> Pressure -> Flags
#< = little-endian byte order
#H = Unsigned short
#I = Unsigned integer
#f = float
PACKET_FORMAT  = "<HIfffH"
PACKET_SIZE = struct.calcsize(PACKET_FORMAT)

#convert individual weather measurements into a single object
def serialize_packet(sequence, timestamp, temperature, humidity, pressure, flags = 0):
    return struct.pack(PACKET_FORMAT, sequence, timestamp, temperature, 
                       humidity, pressure, flags)

#perform the reverse operation of unpacking serialized weather measurements
def deserialize_packet(packet):
    sequence, timestamp, temperature, humidity, pressure, flags = \
        struct.unpack(PACKET_FORMAT, packet)
    return {
        "sequence": sequence,
        "timestamp": timestamp,
        "temperature": temperature,
        "humidity": humidity,
        "pressure": pressure,
        "flags": flags
    }