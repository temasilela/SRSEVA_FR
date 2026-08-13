"""
Generate a self-signed SSL certificate for development.
This allows HTTPS access to the Flask app on network IPs.
"""
import os
import socket
import ipaddress
from datetime import datetime, timedelta
from cryptography import x509
from cryptography.x509.oid import NameOID
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.hazmat.primitives import serialization

def generate_cert():
    """Generate self-signed certificate for local development"""
    # Get local IP address
    hostname = socket.gethostname()
    local_ip = socket.gethostbyname(hostname)
    
    # Create private key
    private_key = rsa.generate_private_key(
        public_exponent=65537,
        key_size=2048,
    )
    
    # Create certificate
    subject = issuer = x509.Name([
        x509.NameAttribute(NameOID.COUNTRY_NAME, "US"),
        x509.NameAttribute(NameOID.STATE_OR_PROVINCE_NAME, "Development"),
        x509.NameAttribute(NameOID.LOCALITY_NAME, "Local"),
        x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Face Attendance Dev"),
        x509.NameAttribute(NameOID.COMMON_NAME, hostname),
    ])
    
    # Build certificate
    builder = x509.CertificateBuilder().subject_name(
        subject
    ).issuer_name(
        issuer
    ).public_key(
        private_key.public_key()
    ).serial_number(
        x509.random_serial_number()
    ).not_valid_before(
        datetime.utcnow()
    ).not_valid_after(
        datetime.utcnow() + timedelta(days=365)
    )
    
    # Add Subject Alternative Names
    san_list = [
        x509.DNSName("localhost"),
        x509.DNSName(hostname),
    ]
    
    # Add IP addresses
    try:
        san_list.append(x509.IPAddress(ipaddress.IPv4Address("127.0.0.1")))
    except:
        pass
    
    try:
        san_list.append(x509.IPAddress(ipaddress.IPv4Address(local_ip)))
    except:
        pass
    
    cert = builder.add_extension(
        x509.SubjectAlternativeName(san_list),
        critical=False,
    ).sign(private_key, hashes.SHA256())
    
    # Write certificate
    cert_path = "cert.pem"
    key_path = "key.pem"
    
    with open(cert_path, "wb") as f:
        f.write(cert.public_bytes(serialization.Encoding.PEM))
    
    with open(key_path, "wb") as f:
        f.write(private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        ))
    
    print("Certificate generated successfully!")
    print(f"   Certificate: {cert_path}")
    print(f"   Private Key: {key_path}")
    print(f"   Valid for: localhost, 127.0.0.1, {local_ip}, {hostname}")
    print(f"\nWARNING: This is a self-signed certificate. Your browser will show a security warning.")
    print(f"   Click 'Advanced' and 'Proceed to site' to continue.")

if __name__ == '__main__':
    try:
        generate_cert()
    except ImportError:
        print("ERROR: cryptography library not installed")
        print("   Install it with: pip install cryptography")
    except Exception as e:
        print(f"ERROR generating certificate: {e}")

