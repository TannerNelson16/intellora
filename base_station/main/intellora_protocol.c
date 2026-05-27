#include "intellora_protocol.h"

#include <string.h>

static void write_u16_be(uint8_t *buffer, uint16_t value)
{
    buffer[0] = (uint8_t)((value >> 8) & 0xFFU);
    buffer[1] = (uint8_t)(value & 0xFFU);
}

static uint16_t read_u16_be(const uint8_t *buffer)
{
    return (uint16_t)(((uint16_t)buffer[0] << 8) | (uint16_t)buffer[1]);
}

uint16_t intellora_protocol_checksum(const uint8_t *data, size_t length)
{
    uint32_t sum = 0;

    for (size_t index = 0; index < length; ++index) {
        sum += data[index];
    }

    return (uint16_t)(sum & 0xFFFFU);
}

bool intellora_protocol_encode(
    const intellora_packet_t *packet,
    uint8_t *buffer,
    size_t buffer_size,
    size_t *encoded_length
)
{
    size_t required_length;
    uint16_t checksum;

    if (packet == NULL || buffer == NULL || encoded_length == NULL) {
        return false;
    }

    if (packet->version != INTELLORA_PROTOCOL_VERSION) {
        return false;
    }

    if (packet->payload_length > INTELLORA_MAX_PAYLOAD_SIZE) {
        return false;
    }

    required_length = INTELLORA_FRAME_OVERHEAD + packet->payload_length;
    if (buffer_size < required_length) {
        return false;
    }

    buffer[0] = packet->version;
    buffer[1] = packet->message_type;
    buffer[2] = packet->flags;
    write_u16_be(&buffer[3], packet->node_id);
    write_u16_be(&buffer[5], packet->sequence);
    write_u16_be(&buffer[7], packet->payload_length);
    memcpy(&buffer[9], packet->payload, packet->payload_length);

    checksum = intellora_protocol_checksum(buffer, required_length - sizeof(uint16_t));
    write_u16_be(&buffer[required_length - sizeof(uint16_t)], checksum);
    *encoded_length = required_length;

    return true;
}

bool intellora_protocol_decode(
    const uint8_t *buffer,
    size_t buffer_length,
    intellora_packet_t *packet
)
{
    uint16_t payload_length;
    uint16_t checksum;
    size_t expected_length;

    if (buffer == NULL || packet == NULL || buffer_length < INTELLORA_FRAME_OVERHEAD) {
        return false;
    }

    payload_length = read_u16_be(&buffer[7]);
    if (payload_length > INTELLORA_MAX_PAYLOAD_SIZE) {
        return false;
    }

    expected_length = INTELLORA_FRAME_OVERHEAD + payload_length;
    if (buffer_length != expected_length) {
        return false;
    }

    checksum = read_u16_be(&buffer[expected_length - sizeof(uint16_t)]);
    if (checksum != intellora_protocol_checksum(buffer, expected_length - sizeof(uint16_t))) {
        return false;
    }

    packet->version = buffer[0];
    packet->message_type = buffer[1];
    packet->flags = buffer[2];
    packet->node_id = read_u16_be(&buffer[3]);
    packet->sequence = read_u16_be(&buffer[5]);
    packet->payload_length = payload_length;
    memset(packet->payload, 0, sizeof(packet->payload));
    memcpy(packet->payload, &buffer[9], payload_length);
    packet->checksum = checksum;

    return packet->version == INTELLORA_PROTOCOL_VERSION;
}
