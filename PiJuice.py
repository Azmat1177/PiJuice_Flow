#!/usr/bin/env python3

import time
import json
import csv
import os
import requests
from datetime import datetime, timezone
from pathlib import Path
from pijuice import PiJuice

# Configuration - UPDATE THIS URL!
BLOCKCHAIN_API_URL = "https://vaccine-brush-preserve-guards.trycloudflare.com/api/iot/batch"
SENSOR_ID = "pijuice-rpi-solar-001"
READING_INTERVAL = 60  
BATCH_INTERVAL = 300   
BATCH_SIZE = 50        

# Directory configuration
BASE_DIR = "/home/pi/Monitoring"
DATA_DIR = os.path.join(BASE_DIR, "data")
CSV_DIR = os.path.join(BASE_DIR, "csv")
LOG_DIR = os.path.join(BASE_DIR, "logs")

# Ensure all directories exist
for directory in [BASE_DIR, DATA_DIR, CSV_DIR, LOG_DIR]:
    Path(directory).mkdir(parents=True, exist_ok=True)

# CSV file path
CSV_FILE = os.path.join(CSV_DIR, f"pijuice_data_{datetime.now().strftime('%Y%m%d')}.csv")
PENDING_FILE = os.path.join(DATA_DIR, "pending_readings.json")

# Initialize PiJuice
pj = PiJuice(1, 0x14)

# Track previous charge level
previous_charge = None

# Pending readings buffer
pending_readings = []


class CSVManager:
    """Manages CSV file operations for local data storage"""
    
    def __init__(self, csv_file):
        self.csv_file = csv_file
        self.fieldnames = [
            'timestamp', 'charge_level_percent', 'battery_status', 'power_input',
            'charging_state', 'battery_voltage_mv', 'battery_current_ma',
            'battery_temp_c', 'io_voltage_mv', 'io_current_ma', 'submitted'
        ]
        self._ensure_csv_exists()
    
    def _ensure_csv_exists(self):
        """Create CSV file with headers if it doesn't exist"""
        if not os.path.exists(self.csv_file):
            with open(self.csv_file, 'w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=self.fieldnames)
                writer.writeheader()
    
    def write_reading(self, data, submitted=False):
        """Write a single reading to CSV"""
        try:
            row = {
                'timestamp': data.get('timestamp', ''),
                'charge_level_percent': data.get('charge_level_percent', ''),
                'battery_status': data.get('battery_status', ''),
                'power_input': data.get('power_input', ''),
                'charging_state': data.get('charging_state', ''),
                'battery_voltage_mv': data.get('battery_voltage_mv', ''),
                'battery_current_ma': data.get('battery_current_ma', ''),
                'battery_temp_c': data.get('battery_temp_c', ''),
                'io_voltage_mv': data.get('io_voltage_mv', ''),
                'io_current_ma': data.get('io_current_ma', ''),
                'submitted': 'Yes' if submitted else 'No'
            }
            
            with open(self.csv_file, 'a', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=self.fieldnames)
                writer.writerow(row)
            
            return True
        except Exception as e:
            print(f"Error writing to CSV: {e}")
            return False
    
    def rotate_if_needed(self):
        """Create new CSV file for new day"""
        new_csv = os.path.join(CSV_DIR, f"pijuice_data_{datetime.now().strftime('%Y%m%d')}.csv")
        if new_csv != self.csv_file:
            self.csv_file = new_csv
            self._ensure_csv_exists()
            print(f"Created new daily CSV: {self.csv_file}")


def load_pending_readings():
    """Load pending readings from disk"""
    global pending_readings
    try:
        if os.path.exists(PENDING_FILE):
            with open(PENDING_FILE, 'r') as f:
                pending_readings = json.load(f)
            print(f"Loaded {len(pending_readings)} pending readings from disk")
    except Exception as e:
        print(f"Error loading pending readings: {e}")
        pending_readings = []


def save_pending_readings():
    """Save pending readings to disk"""
    try:
        with open(PENDING_FILE, 'w') as f:
            json.dump(pending_readings, f, ensure_ascii=True)
    except Exception as e:
        print(f"Error saving pending readings: {e}")


def sanitize_string(value):
    """Remove or replace problematic characters from string values"""
    if isinstance(value, str):
        # First decode any HTML entities that might be present
        import html
        value = html.unescape(value)
        
        # Remove HTML entities manually as backup
        value = value.replace("&quot;", '"').replace("&#34;", '"')
        value = value.replace("&apos;", "'").replace("&#39;", "'")
        value = value.replace("&lt;", "<").replace("&gt;", ">")
        value = value.replace("&amp;", "&")
        
        # Remove quotes entirely to avoid any encoding issues
        value = value.replace('"', '').replace("'", '')
        
        # Remove null bytes and other control characters
        value = value.replace('\x00', '').replace('\r', '').replace('\n', '')
        
        # Strip whitespace
        value = value.strip()
        
        # Ensure it's clean ASCII
        return value.encode('ascii', 'ignore').decode('ascii')
    return value


def sanitize_data_object(data):
    """Deep sanitization of all string values in data object"""
    if isinstance(data, dict):
        return {k: sanitize_data_object(v) for k, v in data.items()}
    elif isinstance(data, list):
        return [sanitize_data_object(item) for item in data]
    elif isinstance(data, str):
        return sanitize_string(data)
    else:
        return data


def get_pijuice_data():
    """Read all relevant PiJuice battery data"""
    global previous_charge
    
    try:
        # Get battery status
        charge_level = pj.status.GetChargeLevel()
        battery_status = pj.status.GetStatus()
        battery_voltage = pj.status.GetBatteryVoltage()
        battery_current = pj.status.GetBatteryCurrent()
        battery_temp = pj.status.GetBatteryTemperature()
        io_voltage = pj.status.GetIoVoltage()
        io_current = pj.status.GetIoCurrent()
        
        # Extract values and sanitize strings IMMEDIATELY
        charge_level_val = charge_level.get('data', 0) if charge_level.get('error') == 'NO_ERROR' else 0
        
        # Get raw status strings and clean them
        raw_battery_stat = str(battery_status.get('data', {}).get('battery', 'UNKNOWN')) if battery_status.get('error') == 'NO_ERROR' else 'UNKNOWN'
        raw_power_in = str(battery_status.get('data', {}).get('powerInput', 'UNKNOWN')) if battery_status.get('error') == 'NO_ERROR' else 'UNKNOWN'
        
        # Sanitize status strings - remove ANY quotes or HTML entities
        battery_stat = sanitize_string(raw_battery_stat)
        power_in = sanitize_string(raw_power_in)
        
        voltage_val = battery_voltage.get('data', 0) if battery_voltage.get('error') == 'NO_ERROR' else 0
        current_val = battery_current.get('data', 0) if battery_current.get('error') == 'NO_ERROR' else 0
        temp_val = battery_temp.get('data', 0) if battery_temp.get('error') == 'NO_ERROR' else 0
        io_voltage_val = io_voltage.get('data', 0) if io_voltage.get('error') == 'NO_ERROR' else 0
        io_current_val = io_current.get('data', 0) if io_current.get('error') == 'NO_ERROR' else 0
        
        
        charging_state = "IDLE"
        
        # Priority 1: Check charge level change over time (MOST RELIABLE)
        if previous_charge is not None and charge_level_val != previous_charge:
            if charge_level_val > previous_charge:
                charging_state = "CHARGING"  # Net charging despite any current flow
            elif charge_level_val < previous_charge:
                charging_state = "DISCHARGING"  # Net discharging
            else:
                charging_state = "IDLE"  # Stable
        # Priority 2: No previous reading - use battery status
        elif battery_stat in ["CHARGING_FROM_IN", "CHARGING_FROM_5V_IO"]:
            # Charger connected - likely charging even if battery assists load
            charging_state = "CHARGING"
        # Priority 3: Check power input status
        elif power_in in ["NOT_PRESENT", "BAD"]:
            # No external power - must be running on battery
            charging_state = "DISCHARGING"
        # Priority 4: Power present, use battery current as hint
        elif power_in in ["PRESENT", "WEAK"]:
            if battery_stat == "NOT_PRESENT":
                charging_state = "IDLE"
            elif abs(current_val) < 50:
                charging_state = "IDLE"  # Trickle/maintenance
            else:
               
                if current_val > 0:
                    charging_state = "CHARGING"
                else:
                    # Battery supplying current - could still be net charging
                    # if input power > total load, but we don't know without history
                    charging_state = "CHARGING" if battery_stat in ["CHARGING_FROM_IN", "CHARGING_FROM_5V_IO"] else "DISCHARGING"
        # Priority 5: Fallback
        else:
            if abs(current_val) < 50:
                charging_state = "IDLE"
            else:
                charging_state = "CHARGING" if current_val > 0 else "DISCHARGING"
        
        # Sanitize charging state as well
        charging_state = sanitize_string(charging_state)
        
        # Create data object with clean timestamp (no quotes in format)
        timestamp_str = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")
        
        data = {
            "charge_level_percent": int(charge_level_val),
            "battery_status": battery_stat,  # Already sanitized
            "power_input": power_in,  # Already sanitized
            "battery_voltage_mv": int(voltage_val),
            "battery_current_ma": int(current_val),
            "battery_temp_c": int(temp_val),
            "io_voltage_mv": int(io_voltage_val),
            "io_current_ma": int(io_current_val),
            "charging_state": charging_state,  # Already sanitized
            "timestamp": timestamp_str
        }
        
        previous_charge = charge_level_val
        return data
        
    except Exception as e:
        print(f"Error reading PiJuice data: {e}")
        import traceback
        traceback.print_exc()
        return None


def submit_batch_to_blockchain():
    """Submit batch of readings to blockchain"""
    global pending_readings
    
    if not pending_readings:
        return True
    
    try:
        # Prepare batch (limit to BATCH_SIZE)
        batch_to_send = pending_readings[:BATCH_SIZE]
        
        # Deep sanitize the entire batch to remove ANY HTML entities
        sanitized_batch = sanitize_data_object(batch_to_send)
        
        # Format readings - extra strip and clean on all values
        readings = []
        for reading in sanitized_batch:
            # Ensure all values are properly typed and cleaned
            clean_reading = {
                "sensorId": str(SENSOR_ID).strip(),
                "data": {
                    "timestamp": str(reading.get("timestamp", "")).strip(),
                    "charge_level_percent": int(reading.get("charge_level_percent", 0)),
                    "battery_status": str(reading.get("battery_status", "UNKNOWN")).strip(),
                    "power_input": str(reading.get("power_input", "UNKNOWN")).strip(),
                    "charging_state": str(reading.get("charging_state", "UNKNOWN")).strip(),
                    "battery_voltage_mv": int(reading.get("battery_voltage_mv", 0)),
                    "battery_current_ma": int(reading.get("battery_current_ma", 0)),
                    "battery_temp_c": int(reading.get("battery_temp_c", 0)),
                    "io_voltage_mv": int(reading.get("io_voltage_mv", 0)),
                    "io_current_ma": int(reading.get("io_current_ma", 0))
                }
            }
            readings.append(clean_reading)
        
        # Create the payload
        payload = {"readings": readings}
        
        print(f"\nSending batch of {len(readings)} readings...")
        
        
        test_json = json.dumps(payload, indent=2)
        if "&quot;" in test_json or "&#34;" in test_json:
            print("WARNING: HTML entities detected in payload! Attempting additional cleanup...")
            # Emergency cleanup
            test_json = test_json.replace("&quot;", "").replace("&#34;", "")
            payload = json.loads(test_json)
        
        print(f"First reading sample:\n{json.dumps(readings[0], indent=2)}")
        
        # Use requests' built-in JSON support - it handles encoding properly
        response = requests.post(
            BLOCKCHAIN_API_URL,
            json=payload,  # Let requests handle JSON encoding
            headers={
                "Accept": "application/json",
                "User-Agent": "PiJuice-Logger/1.0"
            },
            timeout=30
        )
        
        if response.status_code in [200, 201]:
            result = response.json()
            print(f"Batch submitted successfully!")
            print(f"   Items: {result.get('data', {}).get('itemsSubmitted', 'N/A')}")
            print(f"   Transaction: {result.get('data', {}).get('transactionHash', 'N/A')}")
            print(f"   Block: {result.get('data', {}).get('blockNumber', 'N/A')}")
            print(f"   Gas Used: {result.get('data', {}).get('gasUsed', 'N/A')}")
            
            # Remove successfully sent readings
            pending_readings = pending_readings[len(batch_to_send):]
            save_pending_readings()
            
            return True
        else:
            print(f" Batch submission failed: HTTP {response.status_code}")
            print(f"   Response: {response.text[:500]}")
            return False
            
    except requests.exceptions.RequestException as e:
        print(f" Network error (will retry later): {e}")
        return False
    except Exception as e:
        print(f" Unexpected error in batch submission: {e}")
        import traceback
        traceback.print_exc()
        return False


def main():
    """Main loop: read PiJuice data, store locally, and send in batches"""
    global pending_readings
    
    print("=" * 60)
    print("PiJuice Blockchain Logger with CSV Storage Started")
    print(f"Sensor ID: {SENSOR_ID}")
    print(f"API URL: {BLOCKCHAIN_API_URL}")
    print(f"Reading Interval: {READING_INTERVAL} seconds")
    print(f"Batch Interval: {BATCH_INTERVAL} seconds")
    print(f"CSV Directory: {CSV_DIR}")
    print("=" * 60)
    
    # Initialize CSV manager
    csv_manager = CSVManager(CSV_FILE)
    
    # Load any pending readings from previous session
    load_pending_readings()
    
    last_batch_time = time.time()
    
    while True:
        try:
            print(f"\n[{datetime.now().strftime('%Y-%m-%d %H:%M:%S')}] Reading PiJuice data...")
            
            # Read sensor data
            data = get_pijuice_data()
            
            if data:
                # Display data
                print(f"   Charge: {data.get('charge_level_percent')}%")
                print(f"   Battery Status: {data.get('battery_status')}")
                print(f"   Power Input: {data.get('power_input')}")
                print(f"   State: {data.get('charging_state')}")
                print(f"   Voltage: {data.get('battery_voltage_mv')} mV")
                print(f"   Current: {data.get('battery_current_ma')} mA")
                print(f"   Temperature: {data.get('battery_temp_c')}°C")
                
                # Save to CSV immediately
                csv_manager.write_reading(data, submitted=False)
                print(f"Saved to CSV: {csv_manager.csv_file}")
                
                # Add to pending batch
                pending_readings.append(data)
                save_pending_readings()
                print(f"Pending readings in queue: {len(pending_readings)}")
                
                # Check if it's time to send batch
                current_time = time.time()
                if (current_time - last_batch_time >= BATCH_INTERVAL) or (len(pending_readings) >= BATCH_SIZE):
                    if submit_batch_to_blockchain():
                        last_batch_time = current_time
                    else:
                        print(f"Batch will be retried later ({len(pending_readings)} readings queued)")
            else:
                print(" Failed to read PiJuice data")
            
            # Rotate CSV file if new day
            csv_manager.rotate_if_needed()
            
            # Wait for next reading
            print(f" Waiting {READING_INTERVAL} seconds until next reading...")
            time.sleep(READING_INTERVAL)
            
        except KeyboardInterrupt:
            print("\n\n Logger stopped by user")
            print(f" {len(pending_readings)} readings remain queued for submission")
            save_pending_readings()
            break
        except Exception as e:
            print(f" Unexpected error in main loop: {e}")
            import traceback
            traceback.print_exc()
            time.sleep(READING_INTERVAL)


if __name__ == "__main__":
    main()