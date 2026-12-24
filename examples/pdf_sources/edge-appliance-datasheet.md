---
title: Edge Appliance NX Series Datasheet
author: Nimbus Hardware Group
subject: Datasheet
---

# Edge Appliance NX Series

The NX series brings Nimbus storage to factories, ships and other places with slow or unreliable connections. An appliance accepts data locally and synchronises it with the cloud when a connection is available.

## NX-200

The NX-200 is the entry model for small sites. It has 8 TB of usable flash storage, two 10 Gbit/s network ports and 32 GB of memory. The fanless case makes no noise and can be mounted on a wall.

Its power consumption is 45 watts in normal operation and 60 watts at most. It runs from a single external power supply. The part number is 910-0200-01.

## NX-400

The NX-400 is a rack server with one height unit. It has 60 TB of usable flash storage, four 25 Gbit/s network ports and 256 GB of memory. Drives can be exchanged while the system is running.

Its power consumption is 350 watts in normal operation and 480 watts at most. Two redundant power supplies are included. The part number is 910-0400-03.

## NX-450

The NX-450 has the same case as the NX-400 and adds an accelerator for image analysis at the site. It has 40 TB of usable flash storage, two 100 Gbit/s network ports and 512 GB of memory.

Its power consumption is 620 watts in normal operation and 850 watts at most. Because of the additional heat, leave one height unit free above the device. The part number is 910-0450-02.

## Environment

The NX-200 works at temperatures from -20 to 55 degrees Celsius and is protected against dust and splashing water according to IP54. The NX-400 and NX-450 are made for server rooms and need between 10 and 35 degrees Celsius.

All models tolerate a relative humidity between 8 and 90 percent without condensation. The maximum altitude is 3000 metres.

## Operation without a connection

An appliance keeps accepting data when the connection to the cloud is lost. Changes are stored in a queue and transferred in their original order as soon as the connection returns. Without a connection an appliance works for up to 45 days; after that it switches to read-only mode until it has contacted the cloud again.

If the same object was changed at the site and in the cloud, the most recent version wins and the other one is kept as a previous version for 30 days.

## Status light

A steady green light means normal operation. A blinking green light shows that data is being synchronised. Amber means that the appliance has been without a connection for more than an hour. Red means that a drive has failed or that the temperature is too high.

## Installation

Connect the network cable first and then the power supply. The appliance starts within three minutes and shows an activation code on its display. Enter the code in the console under Devices. The code is valid for 15 minutes; hold the front button for five seconds to get a new one.

## Resetting

To erase an appliance, hold the front button for 20 seconds while switching it on. This destroys the encryption key, which makes all local data unreadable at once. Data that has not been synchronised is lost.

## Warranty and service

The warranty is three years and can be extended to five. Replacement parts are shipped on the next working day within Europe and North America. Drives that contain customer data do not have to be returned.
